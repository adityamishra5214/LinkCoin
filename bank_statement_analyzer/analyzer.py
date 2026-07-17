import sys 
import re 
from datetime import datetime
import json 
from collections import defaultdict

import pandas as pd 

""" 
The category of the transcations : 
we maintain a meta  data of the categories and the brands/keyword based on the
expense 
"""

CATEGORY_RULES = { 
    "Food & Dining": ["swiggy", "zomato", "restaurant", "cafe", "food", "eatery","dominos", "mcdonald", "kfc", "starbucks", "bakery"],
    "Groceries": ["bigbasket", "blinkit", "zepto", "grofers", "dmart", "grocery",
                  "reliance fresh", "more supermarket"],
    "Shopping": ["amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa",
                 "shopping", "mall"],
    "Transport": ["uber", "ola", "rapido", "irctc", "indigo", "fuel", "petrol",
                  "diesel", "metro", "toll", "fastag"],
    "Bills & Utilities": ["electricity", "recharge", "airtel", "jio", "vi ",
                           "vodafone", "broadband", "wifi", "gas bill",
                           "water bill", "dth"],
    "Entertainment": ["netflix", "hotstar", "spotify", "prime video", "bookmyshow",
                       "pvr", "inox", "youtube"],
    "Rent & Housing": ["rent", "landlord", "housing society", "maintenance"],
    "Investments": ["mutual fund", "sip", "zerodha", "groww", "upstox",
                     "stocks", "nps", "ppf"],
    "EMI & Loans": ["emi", "loan", "credit card payment", "cc payment"],
    "ATM Withdrawal": ["atm", "cash withdrawal", "cash wdl"],
    "Transfers (UPI/NEFT/IMPS)": ["upi", "neft", "imps", "rtgs", "transfer to",
                                   "sent to", "paytm", "phonepe", "gpay",
                                   "google pay"],
    "Salary/Income": ["salary", "sal credit", "stipend", "interest credit",
                       "refund", "cashback"],
}
DEFAULT_CATEGORY = "Others" 

def categorize(description : str) ->str : 
    desc = (description or "").lower()
    for category, keywords in CATEGORY_RULES.items() : 
        for k in keywords : 
            if k in desc : 
                return category
    return DEFAULT_CATEGORY 


""" 
THIS FUNCTION WAS THEIR TO GIVE YOU THE CATEGORY OF THE TRANSACTION BASED ON THE DESCRIPTION.
"""

#TRUN THE AMOUNT INTO FLOAT  
def _clean_amount(val) : 
    if pd.isna(val) : 
        return 0.0 
    s = str(val) 
    s = re.sub(r"[^\d.\-]", "",s) 
    if s in ("","-",".") : 
        return 0.0 
    try : 
        return float(s) 
    except ValueError : 
        return 0.0 
    
def _clear_dr_cr(val) : 
    if pd.isna(val) : 
        return ""
    s  = str(val).strip().upper()
    if s.startswith("D"):  
        return "DR"
    if s.startswith("C") : 
        return "CR" 
    
    return s 

def load_statement(csv_path  : str ) ->pd.DataFrame : 
    raw = pd.read_csv(csv_path,dtype=str,keep_default_na=False)
    raw.columns = [ c.strip() for c in raw.columns] 
    
   