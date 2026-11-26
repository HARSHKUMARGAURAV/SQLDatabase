# Sales & Organization Analytics (PostgreSQL)

A single PostgreSQL query that combines an employee org chart with 24 months of sales data. It produces a per-employee, per-month report with running totals, growth, rankings, performance streaks, team revenue and top products, plus subtotals and a grand total.

## What It Does

The query is built from a chain of CTEs (common table expressions):

| CTE | Purpose |
|-----|---------|
| `org_tree` | Recursive walk of the `employees` hierarchy, starting at employees with no manager. Tracks `depth`, an ID `path` array, and a readable `full_path` such as `CEO > VP Sales > Rep`. A `<> ALL (path)` check guards against cycles. |
| `monthly` | Revenue and deal count per employee per month for the last 24 months. |
| `monthly_stats` | Window functions over `monthly`: running revenue, month-over-month growth %, 3-month moving average, and rank among all employees for that month. |
| `streaks` | "Gaps and islands" logic that finds consecutive months where an employee's revenue beat their 3-month moving average. |
| `best_streaks` | The longest such streak for each employee. |
| `subtree_revenue` | Total revenue of each manager's whole team (the manager plus everyone below them in the tree). |
| `employee_profile` | Each employee's `full_path` and their top 3 products by revenue, as JSON, using a `LEFT JOIN LATERAL`. |

The final `SELECT` joins these together and uses `GROUPING SETS` to return three levels of detail in one result.

## Output Columns

| Column | Description |
|--------|-------------|
| `org_path` | The employee's position in the org chart (`** ALL **` on the grand total row) |
| `period` | Month as `YYYY-MM`, or `ALL` for employee subtotals and the grand total |
| `revenue` | Total revenue for that row's scope |
| `team_revenue` | Revenue of the employee's whole team (employee rows only) |
| `best_streak` | Longest run of months above the 3-month moving average (employee rows only) |
| `top_products` | JSON array of the employee's top 3 products, each with `product` and `revenue` (employee rows only) |

### Row Types

1. **Employee + month**: one row per employee per month
2. **Employee subtotal**: one row per employee with `period = 'ALL'`
3. **Grand total**: one row with `org_path = '** ALL **'` and `period = 'ALL'`

Rows are sorted so employee rows come first and the grand total comes last.

## Requirements

- **PostgreSQL 9.5 or newer**, because the query uses `GROUPING SETS`, `LATERAL`, `jsonb_agg` and array operators. This is PostgreSQL-specific SQL and will not run unchanged on MySQL, SQL Server or SQLite.
- The following tables:

```sql
employees (id, name, manager_id)        -- manager_id is NULL for top-level employees
sales     (employee_id, product_id, amount, sold_at)
products  (id, name)
```

## Usage

```bash
psql -d your_database -f query.sql
```

Or paste it into any PostgreSQL client such as pgAdmin, DBeaver or DataGrip.

## Notes

- **Time window:** Only sales from the last 24 months (`now() - interval '24 months'`) are included. Change this in the `monthly` CTE.
- **Streak definition:** A month counts toward a streak when its revenue is greater than the average of that month and the two before it.
- **Team revenue:** Includes the manager's own sales as well as their reports' sales.
- **Cycle protection:** Bad data where an employee reports (directly or indirectly) to themselves will not cause an infinite loop.
- **Performance:** For large tables, add indexes on `sales(employee_id, sold_at)`, `sales(product_id)` and `employees(manager_id)`.

```sql
CREATE INDEX idx_sales_employee_date ON sales (employee_id, sold_at);
CREATE INDEX idx_employees_manager  ON employees (manager_id);
```

## Possible Improvements

- Parameterize the time window instead of hard-coding 24 months
- Store the result in a materialized view for faster dashboards
- Add a department or region dimension to the grouping sets

## License

This project is open source and available under the [MIT License](LICENSE).
