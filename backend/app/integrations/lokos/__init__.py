"""LokOS, the government's SHG system: exports in its layout now; the API adapter (`lokos_push`,
`lokos_pull`, `lokos_compare`) once a state grants access.

    mapping.yaml   every exported column: its LokOS label and where that label comes from
    mapping.py     `lokos_mapping` loads and checks it; `render` draws a sheet from it
    export.py      `lokos_export_cutoff`, `lokos_export_meeting`, `lokos_export_profiles`
    xlsx.py        the workbook writer (standard library only)
"""
