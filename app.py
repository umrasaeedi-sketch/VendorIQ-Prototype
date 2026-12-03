
import streamlit as st
import pandas as pd
from rapidfuzz import fuzz
from itertools import combinations
from io import BytesIO

# ---------------------------------
# VENDORIQ - APPLICATION SETTINGS
# ---------------------------------

st.set_page_config(
    page_title="VendorIQ",
    page_icon="🔎",
    layout="wide"
)

st.title("🔎 VendorIQ")
st.subheader("Vendor Master Data Quality Intelligence")

st.markdown(
    "Identify potential duplicate vendor records and "
    "review recorded inactive vendor statuses."
)

# ---------------------------------
# FICTIONAL DEMONSTRATION DATA
# ---------------------------------

def get_demo_data():
    data = [
        ["V001", "ABC Technologies Pvt Ltd", "TAX001",
         "Mumbai", "abc@example.com", "9876543210",
         "Active", "2026-11-03"],

        ["V002", "ABC Technology Private Limited", "TAX001",
         "Mumbai", "abc@example.com", "9876543210",
         "Inactive", "2025-04-12"],

        ["V003", "ABC Technologies", "TAX001",
         "Mumbai", "contact@abc.com", "9876543210",
         "Active", "2026-10-19"],

        ["V004", "Global Solutions Pvt Ltd", "TAX002",
         "Delhi", "global@example.com", "9876500001",
         "Active", "2026-09-10"],

        ["V005", "Global Solutions Private Limited", "TAX002",
         "Delhi", "global@example.com", "9876500001",
         "Inactive", "2025-02-15"],

        ["V006", "Delta Services Pvt Ltd", "TAX003",
         "Pune", "delta@example.com", "9876500002",
         "Active", "2026-10-01"],

        ["V007", "Sunrise Enterprises", "TAX004",
         "Jaipur", "sunrise@example.com", "9876500003",
         "Active", "2026-08-15"],

        ["V008", "Sunrise Enterprise Pvt Ltd", "TAX004",
         "Jaipur", "sunrise@example.com", "9876500003",
         "Blocked", "2025-01-10"],

        ["V009", "Orion Consulting", "TAX005",
         "Bengaluru", "orion@example.com", "9876500004",
         "Pending", "2026-07-20"]
    ]

    columns = [
        "vendor_id", "vendor_name", "tax_id", "address",
        "email", "phone", "status", "last_transaction_date"
    ]

    return pd.DataFrame(data, columns=columns)


# ---------------------------------
# COLUMN NORMALIZATION
# ---------------------------------

def normalize_data(df):
    df = df.copy()

    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.lower()
        .str.replace(" ", "_", regex=False)
        .str.replace("-", "_", regex=False)
    )

    aliases = {
        "vendor_id": ["vendor_id", "vendorid"],
        "vendor_name": ["vendor_name", "name"],
        "tax_id": ["tax_id", "taxid"],
        "address": ["address"],
        "email": ["email", "email_address"],
        "phone": [
            "phone", "contact_number", "contact_no",
            "phone_number"
        ],
        "status": ["status", "vendor_status"],
        "last_transaction_date": [
            "last_transaction_date", "last_transaction"
        ]
    }

    rename = {}

    for standard, possible_names in aliases.items():
        for name in possible_names:
            if name in df.columns:
                rename[name] = standard
                break

    df = df.rename(columns=rename)

    required = [
        "vendor_id", "vendor_name", "tax_id",
        "address", "email", "phone", "status"
    ]

    for col in required:
        if col not in df.columns:
            df[col] = ""

    for col in required:
        df[col] = df[col].fillna("").astype(str).str.strip()

    return df


# ---------------------------------
# DUPLICATE DETECTION
# ---------------------------------

def detect_duplicates(df):
    results = []

    for i, j in combinations(range(len(df)), 2):
        a = df.iloc[i]
        b = df.iloc[j]

        name_score = fuzz.token_sort_ratio(
            a["vendor_name"].lower(),
            b["vendor_name"].lower()
        )

        address_score = fuzz.token_sort_ratio(
            a["address"].lower(),
            b["address"].lower()
        )

        tax_match = (
            bool(a["tax_id"]) and
            a["tax_id"].lower() == b["tax_id"].lower()
        )

        tax_conflict = (
            bool(a["tax_id"]) and
            bool(b["tax_id"]) and
            a["tax_id"].lower() != b["tax_id"].lower()
        )

        email_match = (
            bool(a["email"]) and
            a["email"].lower() == b["email"].lower()
        )

        phone_match = (
            bool(a["phone"]) and
            a["phone"] == b["phone"]
        )

        # Avoid treating different Tax IDs as a match
        # unless there is other strong supporting evidence.
        strong_match = (
            tax_match or
            (email_match and phone_match) or
            (
                tax_conflict is False
                and phone_match
                and name_score >= 85
                and address_score >= 80
            )
        )

        if not strong_match:
            continue

        reasons = []

        if tax_match:
            reasons.append("Tax ID Match")

        if email_match:
            reasons.append("Email Match")

        if phone_match:
            reasons.append("Phone Match")

        if name_score >= 80:
            reasons.append("Similar Vendor Name")

        if address_score >= 80:
            reasons.append("Similar Address")

        results.append({
            "Vendor ID 1": a["vendor_id"],
            "Vendor Name 1": a["vendor_name"],
            "Vendor ID 2": b["vendor_id"],
            "Vendor Name 2": b["vendor_name"],
            "Name Similarity (%)": name_score,
            "Tax ID Match": "Yes" if tax_match else "No",
            "Email Match": "Yes" if email_match else "No",
            "Phone Match": "Yes" if phone_match else "No",
            "Address Similarity (%)": address_score,
            "Matching Evidence": ", ".join(reasons),
            "Review Status": "Needs Human Review"
        })

    return pd.DataFrame(results)


# ---------------------------------
# STATUS CLASSIFICATION
# ---------------------------------

def classify_status(df):
    df = df.copy()

    def get_status(value):
        value = str(value).strip().lower()

        if value in ["active", "approved", "enabled"]:
            return "Active"

        if value in ["inactive", "in-active", "disabled"]:
            return "Inactive"

        if value in ["blocked", "blacklisted"]:
            return "Blocked"

        return "Needs Verification"

    df["Status Category"] = df["status"].apply(get_status)

    return df


# ---------------------------------
# DATA INPUT
# ---------------------------------

st.sidebar.header("VendorIQ Controls")

source = st.sidebar.radio(
    "Choose data source",
    ["Fictional Demo Data", "Upload Vendor CSV"]
)

if source == "Upload Vendor CSV":
    uploaded_file = st.sidebar.file_uploader(
        "Upload vendor CSV",
        type=["csv"]
    )

    if uploaded_file is not None:
        try:
            raw_df = pd.read_csv(uploaded_file)
            vendor_df = normalize_data(raw_df)
        except Exception as e:
            st.error(f"Could not read CSV: {e}")
            st.stop()
    else:
        st.info("Upload a CSV file to continue.")
        st.stop()
else:
    vendor_df = get_demo_data()

vendor_df = normalize_data(vendor_df)
vendor_df = classify_status(vendor_df)

# ---------------------------------
# DASHBOARD
# ---------------------------------

st.divider()

st.header("Vendor Overview")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Total Vendors", len(vendor_df))

c2.metric(
    "Active Vendors",
    (vendor_df["Status Category"] == "Active").sum()
)

c3.metric(
    "Inactive Vendors",
    (vendor_df["Status Category"] == "Inactive").sum()
)

c4.metric(
    "Blocked Vendors",
    (vendor_df["Status Category"] == "Blocked").sum()
)

st.divider()

# ---------------------------------
# MODULE TABS
# ---------------------------------

tab1, tab2, tab3 = st.tabs([
    "🔍 Duplicate Detection",
    "📋 Inactive Vendor Identification",
    "📁 Vendor Master Data"
])

# ---------------------------------
# TAB 1: DUPLICATES
# ---------------------------------

with tab1:

    st.header("Potential Duplicate Vendor Detection")

    st.write(
        "Compare vendor records using Tax ID, email, phone, "
        "name similarity and address similarity."
    )

    duplicates = detect_duplicates(vendor_df)

    if len(duplicates) > 0:

        st.metric(
            "Potential Duplicate Pairs",
            len(duplicates)
        )

        st.warning(
            "These are potential matches. Human verification "
            "is required before merging or changing records."
        )

        st.dataframe(
            duplicates,
            use_container_width=True,
            hide_index=True
        )

        csv_data = duplicates.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Duplicate Report",
            data=csv_data,
            file_name="VendorIQ_Duplicate_Report.csv",
            mime="text/csv"
        )

    else:
        st.success("No potential duplicate pairs detected.")

# ---------------------------------
# TAB 2: INACTIVE VENDORS
# ---------------------------------

with tab2:

    st.header("Inactive Vendor Identification")

    st.write(
        "This module uses the recorded vendor status. "
        "Transaction dormancy alone is not treated as proof "
        "of official inactive status."
    )

    inactive = vendor_df[
        vendor_df["Status Category"] == "Inactive"
    ]

    blocked = vendor_df[
        vendor_df["Status Category"] == "Blocked"
    ]

    active = vendor_df[
        vendor_df["Status Category"] == "Active"
    ]

    verification = vendor_df[
        vendor_df["Status Category"] == "Needs Verification"
    ]

    a, b, c, d = st.columns(4)

    a.metric("Inactive", len(inactive))
    b.metric("Blocked", len(blocked))
    c.metric("Active", len(active))
    d.metric("Needs Verification", len(verification))

    st.subheader("Inactive Vendors")
    st.dataframe(inactive, use_container_width=True, hide_index=True)

    st.subheader("Blocked Vendors")
    st.dataframe(blocked, use_container_width=True, hide_index=True)

    st.subheader("Records Requiring Verification")
    st.dataframe(
        verification,
        use_container_width=True,
        hide_index=True
    )

    csv_data = inactive.to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download Inactive Vendor Report",
        data=csv_data,
        file_name="VendorIQ_Inactive_Vendors.csv",
        mime="text/csv"
    )

# ---------------------------------
# TAB 3: VENDOR MASTER
# ---------------------------------

with tab3:

    st.header("Vendor Master Data")

    st.write("Review the vendor records currently loaded.")

    st.dataframe(
        vendor_df,
        use_container_width=True,
        hide_index=True
    )

    csv_data = vendor_df.to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download Vendor Master Data",
        data=csv_data,
        file_name="VendorIQ_Vendor_Master.csv",
        mime="text/csv"
    )

# ---------------------------------
# FOOTER
# ---------------------------------

st.divider()

st.caption(
    "VendorIQ | Hackathon Proof of Concept | "
    "Potential duplicate matches require human review."
)
