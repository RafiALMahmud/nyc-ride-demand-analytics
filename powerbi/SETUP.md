# Power BI Desktop setup

## Connect to PostgreSQL

Open Power BI Desktop and choose **Home → Get data → PostgreSQL database**. Enter `localhost:5432` as the server and `tlc` as the database. Select **Import** for the data connectivity mode. Choose **Database** authentication and enter the local PostgreSQL username and password. In Navigator, select `public.mv_demand`, `public.mv_net_flow`, and `public.zones`, then choose **Load**.

## Create the model relationships

In Model view, create one-to-many relationships with single-direction filtering from the zone dimension:

- `zones[location_id]` (one) to `mv_demand[pu_location_id]` (many)
- `zones[location_id]` (one) to `mv_net_flow[location_id]` (many)

Keep `zones` on the one side so the borough slicer filters both fact tables.

## Add the measures

In Report view, select the `mv_demand` table and choose **Modeling → New measure**. Add each expression from `measures.dax` as a separate measure. Power BI may ask which table should own each measure; storing all four under `mv_demand` is fine. Format `Avg Fare` as currency and `Avg Duration (min)` as a decimal number.

## Page 1: demand overview

Add a slicer using `zones[borough]`. Add three Card visuals for `[Trips]`, `[Avg Fare]`, and `[Avg Duration (min)]`.

Add a clustered column chart with `mv_demand[hr]` on the X-axis and `[Trips]` as the value. Add a horizontal bar chart with `zones[zone]` as the category and `[Trips]` as the value. On that visual, set a visual-level filter on zone to **Top N**, enter `15`, and use `[Trips]` as the value for ranking.

Add a Matrix with `zones[zone]` in Rows, `mv_demand[hr]` in Columns, and `[Trips]` in Values. In the Values conditional-formatting options, enable background color and use a color scale based on `[Trips]`.

## Page 2: net flow

Add a Matrix with `zones[zone]` in Rows, `mv_net_flow[hr]` in Columns, and `[Net Pickups]` in Values. Add conditional background formatting to the values, with contrasting colors for negative and positive values. The borough slicer can be copied from page 1 if borough filtering is useful on this page.

## CSV fallback

The joined fallback files are generated from the local materialized views and are written under the gitignored `powerbi/export` folder as `mv_demand_zones.csv` and `mv_net_flow_zones.csv`. If the PostgreSQL connector is unavailable, use **Home → Get data → Text/CSV** to import both files, then import `data/taxi_zone_lookup.csv` as the `zones` table. Create the same relationships using `pu_location_id` and `location_id`, and build the report with the same measures and visuals. The joined CSVs include borough and zone labels for inspection even when Power BI uses the separate `zones` dimension for filtering.
