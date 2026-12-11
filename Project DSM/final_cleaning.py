import re
import pandas as pd
import numpy as np
books = pd.read_excel("Book.xlsx")

# Count duplicate IDs
books["n_appearances"] = books["ID"].map(books["ID"].value_counts())
print("IDs appearances:", books["n_appearances"].head(10))

print("Rows before remove duplicates :", len(books))
print("Duplicated IDs:", books["ID"].duplicated().sum())

# Remove duplicates
books = books.drop_duplicates(subset="ID", keep="first").reset_index(drop=True)

print("Rows after removing duplicates:", len(books))
print("Duplicated IDs after cleaning:", books["ID"].duplicated().sum())

print("==================================================================================\n")

#cleaning the detail_reviews_raw column for negative values (-3435.0) to (3435.0)
books['detail_reviews_clean'] = books['detail_reviews_raw'].abs()
print(books[['detail_reviews_raw', 'detail_reviews_clean']].head(10))

print("Negative values before cleaning:",
      (books["detail_reviews_raw"] < 0).sum())

print("Negative values after cleaning:",
      (books["detail_reviews_clean"] < 0).sum())

print("==================================================================================\n")

#cleaning the reviews_raw column (3.4K) to 3400
def convert_reviews(value):
    if pd.isna(value):
        return np.nan
    
    value = re.sub(r'[(),]', '', str(value).strip())  # Remove parentheses and commas

    if "K" in value:
        return float(value.replace("K", "")) * 1000

    return float(value)

books["reviews_raw_numeric"] = (books["reviews_raw"].apply(convert_reviews))
print(books[["reviews_raw", "reviews_raw_numeric"]].head(10))

print("==================================================================================\n")

print("Missing in detail_reviews_clean:",
      books["detail_reviews_clean"].isnull().sum())

print("Missing in reviews_raw_numeric:",
      books["reviews_raw_numeric"].isnull().sum())

print("\nBefore replacement:")
print(books[["detail_reviews_clean", "reviews_raw_numeric"]].tail(10))

#replace missing values
books["detail_reviews_clean"] = (
    books["detail_reviews_clean"].fillna(books["reviews_raw_numeric"]))

print("\nAfter replacement:")
print(books[["detail_reviews_clean", "reviews_raw_numeric"]].tail(10))

# Check missing values after replacement
print("Missing after replacement:",
      books["detail_reviews_clean"].isnull().sum())

#replace missing values with median
median = books["detail_reviews_clean"].notnull().median()
books["detail_reviews_clean"] = books["detail_reviews_clean"].fillna(median)
print(books["detail_reviews_clean"].tail(10))
print("Missing after replacing with median:",
      books["detail_reviews_clean"].isnull().sum())

print("==================================================================================\n")

# Cleaning the Rating column
def clean_rating(value):
    if pd.isna(value):
        return np.nan

    value = str(value).strip()

    if value[0].isdigit():
        return float(value.split()[0])

    return np.nan

books["Rating_clean"] = books["Rating"].apply(clean_rating)
print(books[["Rating", "Rating_clean"]].head(20))

print("==================================================================================\n")

# Cleaning the Pages column
books["Pages_clean"] = books["Pages"].str.replace("pages", "").astype("Int64")
print(books[["Pages", "Pages_clean"]].head(20))
print("Missing values in Pages_clean:", books["Pages_clean"].isnull().sum())
books["Pages_clean"] = books["Pages_clean"].fillna(books["Pages_clean"].median())
print("Missing values after filling with median:", books["Pages_clean"].isnull().sum())

print("==================================================================================\n")
# Cleaning the Weight column
def convert_weight(value):
    if pd.isna(value):
        return np.nan

    value = str(value).strip()
    num = float(value.split()[0])

    if "pounds" in value:
        return round(num * 453.592, 2)

    elif "ounces" in value:
        return round(num * 28.3495, 2)

    else:
        return np.nan

books["Weight_clean"] = books["Weight"].apply(convert_weight)
print(books[["Weight", "Weight_clean"]].head(20))

median = books["Weight_clean"].median()
digital_books = books["Format"].str.contains("Kindle|Audiobook", case=False, na=False)
books.loc[digital_books, "Weight_clean"] = pd.NA
books.loc[~digital_books, "Weight_clean"] = books.loc[~digital_books, "Weight_clean"].fillna(median)

print("==================================================================================\n")

# Cleaning the Price column
def convert_price(value):
    if pd.isna(value):
        return np.nan
    
    value = str(value).strip()

    if "EGP" in value:
        value = value.replace("EGP", "")
        value = value.replace(",", "")
        return float(value.strip())
    else:
        return np.nan

books["Price_clean"] = books["Price"].apply(convert_price)
print(books[["Price", "Price_clean"]].tail(20))
print("==================================================\n")
books["Price_clean"] = books["Price_clean"].where(books["Price_clean"] > 0)
print(books[["Price", "Price_clean"]].tail(20))

print("Missing values in Price_clean:", books["Price_clean"].isnull().sum())
books["Price_clean"] = books["Price_clean"].fillna(books["Price_clean"].median())
print("Missing values after filling with median:", books["Price_clean"].isnull().sum())

print("===================================================================================\n")

# Cleaning the text columns: Title, Author, Publisher, Category, Language, Format
for col in ["Title", "Author", "Publisher", "Category", "Language", "Format"]:
    books[col] = books[col].str.replace(r"\s+", " ", regex=True).str.strip()
    books[col] = books[col].str.lower()  
    
for col in ["Author", "Format" ,"Publisher", "Category", "Language" ]:
    books[col] = books[col].fillna("Unknown")
 
# Cleaning the Format column
books["Format_clean"] = books["Format"].replace({ 
    "Kindle Edition": "Kindle",
    "Audible Audiobook": "Audiobook",
    "Perfect Paperback": "Paperback",
    "Mass Market Paperback": "Mass Market"})

print("==================================================================================\n")

# Final selection of columns and renaming
final = books[[
    "ID",
    "Title",
    "Author",
    "Format_clean",
    "Publisher",
    "Category",
    "Rank",
    "publication_date",
    "Language",
    "Pages_clean",
    "Weight_clean",
    "Price_clean",
    "Rating_clean",
    "detail_reviews_clean"
]].rename(columns={
    "Format_clean": "Format",
    "Pages_clean": "Pages",
    "Weight_clean": "Weight_g",
    "Price_clean": "Price_EGP",
    "Rating_clean": "Rating",
    "detail_reviews_clean": "Review_count"
})

missing = final.isna().sum()
print("Missing values:\n", missing)


print("Final shape:", final.shape)

# Check missing values
missing = final.isna().sum()
print("Missing values:\n", missing)

# Save cleaned data
final.to_excel("cleaned_books.xlsx", index=False)
