# Data Contract

The upstream data-processing agent is the source of processed numerical truth.

For each report run, the user may provide a local directory path. The report team must inspect that directory and create `run-context.md` before drafting.

## Expected Processed Data

The input directory may include:

- `指标结果汇总.xlsx`
- `港股个股.xlsx`
- `*_摘要.json`
- Chart images or chart-data folders
- Data appendix folders
- Validation or acceptance folders
- Key-indicator notes
- Data-processing logs
- Methodology notes
- Optional external research materials

The directory may use different names or contain nested folders. The Release Manager records discovered files and classifies them before downstream agents use them.

## Data Authority

Processed data outputs control:

- Numerical values
- Metric definitions
- Reporting period
- Version selection
- Chart data
- Validation status

External research materials may not override these items.

## Missing Inputs

If required processed data is missing, the Release Manager records the gap in `run-context.md`. Drafting may proceed only when the missing input does not affect the requested report scope.

## Single-Stock Boundary

Company-level data may support contribution analysis. It must not become a single-stock deep dive, valuation call, or company recommendation in the first version.
