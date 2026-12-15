# Project Memory: dbt analytics

Stable facts for `github.com/gametimesf/dbt-analytics`.

## Rules

- Store only stable facts specific to this repository.
- For version-sensitive dbt advice, check current official docs and release
  information, then verify the actual Cloud run version from logs or artifacts.
  Do not infer Fusion behavior from Core or from the release channel name.

## Facts

- Build downstream dbt models from `stg_*` models whenever the source data is
  available there. Staging models are the cleaned, ready-to-use interface;
  avoid reaching around them to raw sources or legacy core models for fields
  that staging already exposes.
- Name staging models `stg_<source>__<table>` and let
  `macros/utils/general/generate_alias_name.sql` derive the production alias
  from the final `__` segment. Keep `__` out of a base model's table suffix
  (for example, `archive_page_report`) to avoid collisions in `SOURCE_DB`.
  Declare raw source names as they exist in Snowflake (for example,
  `archive__page_report`); use `identifier` only for an intentional mapping
  between different logical and physical source names.
- Data API models should preserve staging-only lineage. For event-to-performer
  mapping, prefer `stg_mongo__events` and extract primary/secondary performer
  IDs there instead of depending on legacy core `mongo__events`.
- Branch rules can require commit status contexts that differ from GitHub check
  run names. In `dbt-analytics`, the `dbt QA` workflow forwards required
  `dbt QA / ...` commit statuses for branch protection.
- In `dbt-analytics`, expensive staging models over external tables or window
  functions should bound non-production builds while preserving production
  behavior, because CI uses sampled/modified-state builds and can time out on
  unbounded first runs.
