import re
import pandas as pd
import numpy as np
books = pd.read_excel("Book.xlsx")

# Count duplicate IDs
books["n_appearances"] = books["ID"].map(books["ID"].value_counts())

print("Rows before:", len(books))
print("Duplicated IDs:", books["ID"].duplicated().sum())

# Remove duplicates by keeping the row with the most filled values
books = (books.assign(filled=books.notna().sum(axis=1))
               .sort_values("filled", ascending=False)
               .drop_duplicates("ID")
               .drop(columns="filled")
               .sort_index()
               .reset_index(drop=True))
print("=======================")
print("Rows after:", len(books))
print("Duplicated IDs:", books["ID"].duplicated().sum())

print("==================================================================================\n")
# Cleaning the text columns: Title, Author, Publisher, Category, Language, Format
text_cols = ["Title", "Author", "Publisher", "Category", "Language", "Format"]
for col in text_cols:
    books[col] = (books[col].str.replace(r"\s+", " ", regex=True).str.strip())
    books[col] = books[col].fillna("unknown")
    books[col] = books[col].str.lower()

books["Format_clean"] = books["Format"].replace({
    "kindle edition": "kindle",
    "audible audiobook": "audiobook",
    "perfect paperback": "paperback",
    "mass market paperback": "mass market",
    "unknown binding": "unknown"})
print(books["Format_clean"].value_counts()) 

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
print(books[["Rating", "Rating_clean"]].head(10))
print("Missing values in Rating_clean:", books["Rating_clean"].isnull().sum())

print("===================================================================================\n")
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

print("===========================================")
# Fill missing values in detail_reviews_clean with 0 where both detail_reviews_clean and Rating_clean are NaN
no_reviews = books["detail_reviews_clean"].isna() & books["Rating_clean"].isna()
books.loc[no_reviews, "detail_reviews_clean"] = 0

print("Filled with 0:", no_reviews.sum())
print("Still NaN has Rating but no reviews:", books["detail_reviews_clean"].isna().sum())

books["detail_reviews_clean"] = books["detail_reviews_clean"].astype("Int64")
print(books["detail_reviews_clean"].tail(10))

print("==================================================================================\n")
# Cleaning the Pages column
books["Pages_clean"] = books["Pages"].str.replace("pages", "").astype("Int64")
print(books[["Pages", "Pages_clean"]].head(20))

audio = books["Format_clean"].isin(["audiobook", "audio cd"])
med_pages = books.groupby("Format_clean")["Pages_clean"].transform("median").round().astype("Int64")

# Fill missing values
books["Pages_clean"] = books["Pages_clean"].fillna(med_pages)

books["Pages_clean"] = books["Pages_clean"].fillna(books.loc[~audio, "Pages_clean"].median())

books.loc[audio, "Pages_clean"] = np.nan

print("\n=====================")
print(books[["Format_clean", "Pages", "Pages_clean"]].iloc[80:100])
print("Missing values after filling (audio):", books["Pages_clean"].isnull().sum())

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
print(books[["Weight", "Weight_clean"]].head(10))

print("===============================\n")

print("Missing values in Weight_clean:", books["Weight_clean"].isnull().sum())

# Fill missing values based on Format_clean
no_weight = books["Format_clean"].isin(["kindle", "audiobook"])

lower_weight = books["Format_clean"].isin(["pamphlet", "sheet music", "calendar", "audio cd", "dvd-rom"])

upper_weight = books["Format_clean"].isin([
    "hardcover", "board book", "japanese hardcover", "leather bound", "imitation leather", "vinyl bound", "rag book"])

mid_weight = ~no_weight & ~lower_weight & ~upper_weight

# Calculate medians for each group
med_lower = round(books.loc[lower_weight, "Weight_clean"].median(), 2)
med_upper = round(books.loc[upper_weight, "Weight_clean"].median(), 2)
med_mid   = round(books.loc[mid_weight,   "Weight_clean"].median(), 2)

books.loc[books["Weight_clean"].isnull() & no_weight, "Weight_clean"] = pd.NA
books.loc[books["Weight_clean"].isnull() & lower_weight, "Weight_clean"] = med_lower
books.loc[books["Weight_clean"].isnull() & upper_weight, "Weight_clean"] = med_upper
books.loc[books["Weight_clean"].isnull() & mid_weight, "Weight_clean"] = med_mid

print("Medians:", med_lower, med_mid , med_upper)
print("Missing values after filling:", books["Weight_clean"].isnull().sum())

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
# Calculate median for each Format
med_fmt = books.groupby("Format_clean")["Price_clean"].transform("median")

# Fill missing values with Format median
books["Price_clean"] = books["Price_clean"].fillna(med_fmt)

# Fill remaining missing values with overall median
books["Price_clean"] = books["Price_clean"].fillna(books["Price_clean"].median())
print("Missing values in Price_clean:", books["Price_clean"].isnull().sum())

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

# Check missing values
missing = final.isna().sum()
print("Missing values:\n", missing)
print("Final shape:", final.shape)
'''
# Save cleaned data
final.to_excel("cleaned_books.xlsx", index=False)
'''