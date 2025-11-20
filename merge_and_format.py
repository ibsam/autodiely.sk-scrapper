"""
Merge Multiple Scraper CSVs and Fix IDs
- Merges all autodiely_data_*.csv files
- Assigns unique sequential IDs for Brand, Model, Engine
- Applies Excel formatting
"""

import pandas as pd
import glob
import os
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

print("="*60)
print("AUTODIELY CSV MERGER & FORMATTER")
print("="*60)

# Step 1: Find all CSV files
csv_pattern = 'autodiely_data*.csv'
csv_files = sorted(glob.glob(csv_pattern))

if not csv_files:
    print(f"❌ No CSV files found matching pattern: {csv_pattern}")
    print("Make sure CSV files are in the current directory")
    exit(1)

print(f"\n✓ Found {len(csv_files)} CSV files:")
for i, file in enumerate(csv_files, 1):
    size_mb = os.path.getsize(file) / (1024 * 1024)
    print(f"  {i}. {file} ({size_mb:.2f} MB)")

# Step 2: Read and merge all CSVs
print("\n📂 Reading CSV files...")
dfs = []
total_records = 0

for csv_file in csv_files:
    try:
        df = pd.read_csv(csv_file)
        records = len(df)
        dfs.append(df)
        total_records += records
        print(f"  ✓ {csv_file}: {records:,} records")
    except Exception as e:
        print(f"  ❌ Error reading {csv_file}: {e}")

if not dfs:
    print("❌ No data loaded!")
    exit(1)

# Merge all dataframes
print("\n🔗 Merging dataframes...")
merged_df = pd.concat(dfs, ignore_index=True)
print(f"✓ Total records after merge: {len(merged_df):,}")

# Step 3: Fix IDs - Assign unique sequential IDs
print("\n🔧 Fixing IDs...")

# Create ID mappings for unique values
brand_mapping = {}
model_mapping = {}
engine_mapping = {}

brand_counter = 1
model_counter = 1
engine_counter = 1

# Store original counts
original_brands = merged_df['Brand'].nunique()
original_models = merged_df['Model '].nunique()
original_engines = merged_df['Engine'].nunique()

print(f"  Unique brands: {original_brands}")
print(f"  Unique models: {original_models}")
print(f"  Unique engines: {original_engines}")

# Assign new IDs
new_brand_ids = []
new_model_ids = []
new_engine_ids = []

for idx, row in merged_df.iterrows():
    # Brand ID
    brand = row['Brand']
    if brand not in brand_mapping:
        brand_mapping[brand] = float(brand_counter)
        brand_counter += 1
    new_brand_ids.append(brand_mapping[brand])
    
    # Model ID
    model = row['Model ']
    if model not in model_mapping:
        model_mapping[model] = float(model_counter)
        model_counter += 1
    new_model_ids.append(model_mapping[model])
    
    # Engine ID
    engine = row['Engine']
    if engine not in engine_mapping:
        engine_mapping[engine] = float(engine_counter)
        engine_counter += 1
    new_engine_ids.append(engine_mapping[engine])

# Replace old IDs with new ones
merged_df['BRAND_ID'] = new_brand_ids
merged_df['MODEL_ID'] = new_model_ids
merged_df['engine_Id'] = new_engine_ids

print(f"✓ Assigned {len(brand_mapping)} unique brand IDs")
print(f"✓ Assigned {len(model_mapping)} unique model IDs")
print(f"✓ Assigned {len(engine_mapping)} unique engine IDs")

# Step 4: Remove duplicates (if any)
original_count = len(merged_df)
merged_df = merged_df.drop_duplicates()
duplicates_removed = original_count - len(merged_df)

if duplicates_removed > 0:
    print(f"✓ Removed {duplicates_removed:,} duplicate records")

# Step 5: Sort data
print("\n📊 Sorting data...")
merged_df = merged_df.sort_values(['Brand', 'Model ', 'Engine', 'Category'])
merged_df = merged_df.reset_index(drop=True)

# Step 6: Save merged CSV (intermediate)
merged_csv = 'autodiely_data_merged.csv'
print(f"\n💾 Saving merged CSV: {merged_csv}")
merged_df.to_csv(merged_csv, index=False)
print(f"✓ Saved {len(merged_df):,} records")

# Step 7: Create formatted Excel file
output_excel = 'autodiely_data_formatted.xlsx'
print(f"\n🎨 Creating formatted Excel: {output_excel}")

# Save to Excel first
merged_df.to_excel(output_excel, index=False, sheet_name='Auto Parts Data', engine='openpyxl')

# Load workbook for formatting
wb = load_workbook(output_excel)
ws = wb.active

# Define styles
header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
header_font = Font(bold=True, color="FFFFFF", size=12)
header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

# Alternating row colors
row_fill_1 = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
row_fill_2 = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

# Border style
thin_border = Border(
    left=Side(style='thin', color='D3D3D3'),
    right=Side(style='thin', color='D3D3D3'),
    top=Side(style='thin', color='D3D3D3'),
    bottom=Side(style='thin', color='D3D3D3')
)

# Cell alignment
cell_alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)

print("  Formatting header...")
# Format header row
for cell in ws[1]:
    cell.fill = header_fill
    cell.font = header_font
    cell.alignment = header_alignment
    cell.border = thin_border

print("  Formatting data rows...")
# Format data rows with alternating colors
for row_idx, row in enumerate(ws.iter_rows(min_row=2, max_row=ws.max_row), start=2):
    fill = row_fill_1 if row_idx % 2 == 0 else row_fill_2
    for cell in row:
        cell.fill = fill
        cell.alignment = cell_alignment
        cell.border = thin_border
    
    # Progress indicator for large files
    if row_idx % 10000 == 0:
        print(f"    Formatted {row_idx:,} rows...")

print("  Auto-adjusting column widths...")
# Auto-adjust column widths
for column in ws.columns:
    max_length = 0
    column_letter = get_column_letter(column[0].column)
    
    for cell in column:
        try:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        except:
            pass
    
    adjusted_width = min(max_length + 2, 50)  # Cap at 50 characters
    ws.column_dimensions[column_letter].width = adjusted_width

# Freeze the header row
ws.freeze_panes = 'A2'

# Save the formatted workbook
print("  Saving formatted Excel...")
wb.save(output_excel)

# Step 8: Summary
print("\n" + "="*60)
print("✅ MERGE & FORMAT COMPLETE!")
print("="*60)
print(f"📁 Input files: {len(csv_files)}")
print(f"📊 Total records: {len(merged_df):,}")
print(f"🏷️  Unique brands: {len(brand_mapping)}")
print(f"🚗 Unique models: {len(model_mapping)}")
print(f"⚙️  Unique engines: {len(engine_mapping)}")
print(f"📂 Merged CSV: {merged_csv}")
print(f"📊 Formatted Excel: {output_excel}")
print("="*60)

# Display sample data
print("\n📋 Sample data (first 5 rows):")
print(merged_df.head().to_string(index=False))

# Statistics by brand
print("\n📈 Records per brand:")
brand_counts = merged_df['Brand'].value_counts().head(10)
for brand, count in brand_counts.items():
    print(f"  {brand}: {count:,} records")

# Statistics by category
print("\n📈 Records per category:")
category_counts = merged_df['Category'].value_counts()
for category, count in category_counts.items():
    print(f"  {category}: {count:,} records")

print("\n✅ Done!")