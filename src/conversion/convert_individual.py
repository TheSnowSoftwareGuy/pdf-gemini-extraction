# Snow & Ice Individual JSON Files -> Phoenix CSVs
# Creates:
#   - /mnt/data/phoenix_per_event_curves.csv
#   - /mnt/data/fixed_seasonal_pricing.csv
#   - /mnt/data/adhoc_pricing_rates.csv

import json, re, os
from collections import defaultdict, Counter
from typing import Optional, Tuple, List, Dict, Any
import pandas as pd
from pathlib import Path
from datetime import datetime
import glob

# Get the current script's directory
current_dir = Path(__file__).parent  # This is .../conversion/
project_root = current_dir.parent.parent  # Go up 2 levels to project root

INDIVIDUAL_RESULTS_DIR = project_root / "results" / "individual_results"
TEMPLATE_PATH = "C:/Users/PatrickHull/Downloads/clearing-curves.csv"

# Ensure the output directory exists
output_dir = project_root / "results" / "converted_results"
output_dir.mkdir(parents=True, exist_ok=True)

PER_EVENT_OUTPUT_FILE = output_dir / f"per_event_curves_individual_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
FIXED_SEASONAL_OUTPUT_FILE = output_dir / f"fixed_seasonal_pricing_individual_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
ADHOC_OUTPUT_FILE = output_dir / f"adhoc_pricing_rates_individual_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"


def read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_csv_if_exists(path: str) -> Optional[pd.DataFrame]:
    if os.path.exists(path):
        try:
            return pd.read_csv(path)
        except Exception:
            return pd.read_csv(path, encoding="latin-1")
    return None

def load_individual_results(directory: Path) -> List[Dict[str, Any]]:
    """Load all individual result files from the directory"""
    results = []
    json_files = list(directory.glob("*_result.json"))
    
    print(f"Found {len(json_files)} individual result files")
    
    for json_file in json_files:
        try:
            data = read_json(str(json_file))
            # Extract filename without the _result.json suffix
            filename = json_file.stem.replace("_result", "")
            results.append({
                "filename": filename,
                "success": True,
                "data": data
            })
        except Exception as e:
            print(f"Error loading {json_file}: {e}")
            results.append({
                "filename": str(json_file),
                "success": False,
                "error": str(e)
            })
    
    return results

# Load all individual results
individual_results = load_individual_results(INDIVIDUAL_RESULTS_DIR)
template_df = read_csv_if_exists(TEMPLATE_PATH)

template_cols = list(template_df.columns) if template_df is not None else []
template_snow_cols = [c for c in template_cols if str(c).strip().startswith("[Snow]")]
template_non_snow_cols = [c for c in template_cols if c not in template_snow_cols]
template_has_per_inch = "Per Inch Price" in template_cols

fallback_non_snow_cols = [
    "Property ID #","Customer Name","Street","City","State","Zip",
    "Version (Service Type)","Version (Unit)",
    "Vendor Contract Start Date","Vendor Contract End Date",
    "Account Rep","Derivative Contract Start Date","Derivative Contract End Date","Derivative Category In Place"
]
if not template_non_snow_cols:
    template_non_snow_cols = fallback_non_snow_cols.copy()
else:
    for col in fallback_non_snow_cols:
        if col not in template_non_snow_cols:
            template_non_snow_cols.append(col)
if not template_has_per_inch:
    template_cols.append("Per Inch Price")

def to_float(s: str) -> Optional[float]:
    try:
        return float(s)
    except Exception:
        return None

NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")

def parse_snow_depth_range(raw: Optional[str]) -> Tuple[Optional[float], Optional[float], bool, bool]:
    if raw is None:
        return (None, None, False, False)
    s = str(raw).strip()
    s_lower = s.lower().replace("in", "").replace("inch", "").replace("inches", "")
    s_lower = s_lower.replace(""", '"').replace(""", '"').replace("'", "'").replace("'", "'")
    s_lower = s_lower.replace("′", "'").replace("″", '"')
    s_lower = re.sub(r"\s+", " ", s_lower)
    s_lower = s_lower.replace("any depth", "").replace("any", "")
    has_plus = "+" in s_lower
    nums = [to_float(m.group(1)) for m in NUM_RE.finditer(s_lower)]
    nums = [x for x in nums if x is not None]
    if has_plus and nums:
        lower = nums[0]
        return (lower, None, True, True)
    if len(nums) >= 2:
        return (nums[0], nums[1], False, True)
    if len(nums) == 1 and not has_plus:
        return (None, nums[0], False, True)
    return (None, None, False, False)

def format_threshold(upper: float) -> str:
    return f"[Snow] {upper:.2f}"

def normalize_unit(u: Optional[str]) -> Optional[str]:
    if u is None:
        return None
    s = str(u).strip()
    s_lower = s.lower()
    if s_lower in {"per occurrence","per_occurrence","per-occurrence","per occ","per occ.", "peroccurrence"}:
        return "per_occurrence"
    if s_lower in {"per app","per application","per_app","per-app","perapp"}:
        return "per_app"
    if s_lower in {"per hour","per_hour","per-hour","hour","hr","per hr","per-hr"}:
        return "per_hour"
    if "t&m" in s_lower or s.strip().upper() == "T&M":
        return "T&M"
    return s

def get_address(info: dict) -> Dict[str, Any]:
    addr = info.get("customer_info", {}).get("address", {}) if info else {}
    return {
        "Street": addr.get("street", ""),
        "City": addr.get("city", ""),
        "State": addr.get("state", ""),
        "Zip": addr.get("zip", ""),
    }

def get_customer_name(info: dict) -> str:
    return (info.get("customer_info", {}) or {}).get("name", "")

def get_contract_period(info: dict):
    cp = (info.get("contract_details", {}) or {}).get("contract_period", {}) or {}
    return (cp.get("start_date", ""), cp.get("end_date", ""))

# Collect all [Snow] upper thresholds from data
all_thresholds = set()
for rec in individual_results:
    if not rec.get("success"):
        continue
    pdata = (rec.get("data", {}) or {}).get("pricing_data", {}) or {}
    for arr_name in ("snow_plowing", "sidewalk_services"):
        for item in pdata.get(arr_name, []) or []:
            _, upper, is_plus, is_numeric = parse_snow_depth_range(item.get("snow_depth_range"))
            if is_numeric and (upper is not None) and not is_plus:
                all_thresholds.add(round(float(upper), 2))

# thresholds present in the template, union them
template_thresholds = set()
for col in template_snow_cols:
    m = re.search(r"\[Snow\]\s*([0-9]+(?:\.[0-9]+)?)", str(col))
    if m:
        template_thresholds.add(round(float(m.group(1)), 2))

union_thresholds = sorted(set(list(all_thresholds) + list(template_thresholds)))
snow_columns = [format_threshold(u) for u in union_thresholds]

final_per_event_cols = []
final_per_event_cols.extend(template_non_snow_cols)
for col in fallback_non_snow_cols:
    if col not in final_per_event_cols:
        final_per_event_cols.append(col)
for sc in snow_columns:
    if sc not in final_per_event_cols:
        final_per_event_cols.append(sc)
if "Per Inch Price" not in final_per_event_cols:
    final_per_event_cols.append("Per Inch Price")
for c in template_cols:
    if c not in final_per_event_cols:
        final_per_event_cols.append(c)

per_event_rows = []

def compute_row_unit(items: List[dict]) -> Optional[str]:
    units_closed = [normalize_unit(i.get("price_unit")) for i in items
                    if parse_snow_depth_range(i.get("snow_depth_range"))[1] is not None
                    and not parse_snow_depth_range(i.get("snow_depth_range"))[2]]
    if units_closed:
        return Counter(units_closed).most_common(1)[0][0]
    for i in items:
        _, _, is_plus, _ = parse_snow_depth_range(i.get("snow_depth_range"))
        if is_plus:
            return normalize_unit(i.get("price_unit"))
    for i in items:
        if i.get("price_unit"):
            return normalize_unit(i.get("price_unit"))
    return ""

for rec in individual_results:
    if not rec.get("success"):
        continue
    fn = rec.get("filename", "")
    info = rec.get("data", {}) or {}
    pdata = (info.get("pricing_data", {}) or {})
    address = get_address(info)
    start_date, end_date = get_contract_period(info)
    customer_name = get_customer_name(info)

    service_items = defaultdict(list)
    for arr_name in ("snow_plowing", "sidewalk_services"):
        for item in pdata.get(arr_name, []) or []:
            lower, upper, is_plus, is_numeric = parse_snow_depth_range(item.get("snow_depth_range"))
            if is_plus or (is_numeric and upper is not None):
                service_items[str(item.get("service_type", "")).strip()].append(item)

    for service_type, items in service_items.items():
        row = {c: "" for c in final_per_event_cols}
        row["Property ID #"] = fn
        row["Customer Name"] = customer_name
        row.update(address)
        row["Vendor Contract Start Date"] = start_date
        row["Vendor Contract End Date"] = end_date
        row["Version (Service Type)"] = service_type
        row["Version (Unit)"] = compute_row_unit(items) or ""

        upper_to_price = {}
        numeric_uppers = []
        upper_to_lower = {}
        per_inch_prices = []
        for it in items:
            lower, upper, is_plus, is_numeric = parse_snow_depth_range(it.get("snow_depth_range"))
            price = it.get("price")
            if is_plus:
                if price is not None and price != "":
                    per_inch_prices.append(price)
            elif is_numeric and upper is not None:
                u = round(float(upper), 2)
                if u not in upper_to_price or (upper_to_price[u] in (None, "")):
                    upper_to_price[u] = price
                numeric_uppers.append(u)
                if lower is not None:
                    lo = round(float(lower), 2)
                    if u not in upper_to_lower:
                        upper_to_lower[u] = lo
                    else:
                        upper_to_lower[u] = min(upper_to_lower[u], lo)

        numeric_uppers = sorted(set(numeric_uppers))
        min_upper = numeric_uppers[0] if numeric_uppers else None
        first_lower_bound = upper_to_lower.get(min_upper, None)

        for u in union_thresholds:
            col = format_threshold(u)
            if u in upper_to_price:
                row[col] = upper_to_price[u]
            else:
                if first_lower_bound is not None and u < first_lower_bound:
                    row[col] = 0

        if per_inch_prices:
            row["Per Inch Price"] = per_inch_prices[0]

        per_event_rows.append(row)

per_event_df = pd.DataFrame(per_event_rows, columns=final_per_event_cols)
per_event_df.to_csv(PER_EVENT_OUTPUT_FILE, index=False)

# Fixed seasonal
fixed_rows = []
for rec in individual_results:
    if not rec.get("success"):
        continue
    fn = rec.get("filename", "")
    info = rec.get("data", {}) or {}
    pdata = (info.get("pricing_data", {}) or {})
    customer_name = get_customer_name(info)
    address = get_address(info)
    for item in pdata.get("fixed_seasonal", []) or []:
        ps = (item.get("payment_structure") or {}) if isinstance(item.get("payment_structure"), dict) else {}
        fixed_rows.append({
            "Property ID #": fn, "Customer Name": customer_name,
            "Street": address.get("Street",""), "City": address.get("City",""),
            "State": address.get("State",""), "Zip": address.get("Zip",""),
            "Season Year": item.get("season_year",""),
            "Total Amount": item.get("total_amount",""),
            "Number of Payments": ps.get("number_of_payments",""),
            "Payment Amount": ps.get("payment_amount",""),
            "Payment Frequency": ps.get("payment_frequency",""),
            "Included Services": item.get("included_services",""),
            "Excluded Services": item.get("excluded_services",""),
        })
fixed_cols = ["Property ID #","Customer Name","Street","City","State","Zip",
              "Season Year","Total Amount","Number of Payments","Payment Amount","Payment Frequency",
              "Included Services","Excluded Services"]
pd.DataFrame(fixed_rows, columns=fixed_cols).to_csv(FIXED_SEASONAL_OUTPUT_FILE, index=False)

# Adhoc
def push_adhoc(rows, category, fn, info, name, price, unit, notes):
    address = get_address(info)
    rows.append({
        "Property ID #": fn, "Customer Name": get_customer_name(info),
        "Street": address.get("Street",""), "City": address.get("City",""),
        "State": address.get("State",""), "Zip": address.get("Zip",""),
        "Service Category": category, "Service Name": name,
        "Price": price, "Price Unit": unit, "Condition/Notes": notes
    })

adhoc_rows = []
for rec in individual_results:
    if not rec.get("success"):
        continue
    fn = rec.get("filename", "")
    info = rec.get("data", {}) or {}
    pdata = (info.get("pricing_data", {}) or {})

    for it in pdata.get("salt_services", []) or []:
        push_adhoc(adhoc_rows, "Salt Services", fn, info, it.get("service_name",""),
                   it.get("price",""), it.get("price_unit",""), it.get("condition",""))

    for it in pdata.get("special_services", []) or []:
        push_adhoc(adhoc_rows, "Special Services", fn, info, it.get("service_name",""),
                   it.get("price",""), it.get("price_unit",""), "")

    for it in pdata.get("additional_services", []) or []:
        push_adhoc(adhoc_rows, "Additional Services", fn, info, it.get("service_name",""),
                   it.get("price",""), it.get("price_unit",""), it.get("notes",""))

    # Also include non-tiered Snow/Sidewalk rows as Adhoc so none are lost
    def include_adhoc_from(arr_name, label):
        for it in pdata.get(arr_name, []) or []:
            lower, upper, is_plus, is_numeric = parse_snow_depth_range(it.get("snow_depth_range"))
            if (not is_plus) and (not (is_numeric and upper is not None)):
                push_adhoc(adhoc_rows, label, fn, info, it.get("service_type",""),
                           it.get("price",""), it.get("price_unit",""), "")
    include_adhoc_from("snow_plowing", "Snow Plowing (Adhoc)")
    include_adhoc_from("sidewalk_services", "Sidewalk Services (Adhoc)")

adhoc_cols = ["Property ID #","Customer Name","Street","City","State","Zip",
              "Service Category","Service Name","Price","Price Unit","Condition/Notes"]
pd.DataFrame(adhoc_rows, columns=adhoc_cols).to_csv(ADHOC_OUTPUT_FILE, index=False)

print(f"Processing complete!")
print(f"Processed {len([r for r in individual_results if r.get('success')])} successful files")
print(f"Per-event curves saved to: {PER_EVENT_OUTPUT_FILE}")
print(f"Fixed seasonal pricing saved to: {FIXED_SEASONAL_OUTPUT_FILE}")
print(f"Adhoc pricing rates saved to: {ADHOC_OUTPUT_FILE}")
