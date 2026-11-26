
WITH RECURSIVE org_tree AS (
    SELECT
        e.id,
        e.name,
        e.manager_id,
        0 AS depth,
        ARRAY[e.id] AS path,
        e.name::text AS full_path
    FROM employees e
    WHERE e.manager_id IS NULL

    UNION ALL

    SELECT
        e.id,
        e.name,
        e.manager_id,
        t.depth + 1,
        t.path || e.id,
        t.full_path || ' > ' || e.name
    FROM employees e
    JOIN org_tree t ON t.id = e.manager_id
    WHERE e.id <> ALL (t.path)
),

monthly AS (
    SELECT
        s.employee_id,
        date_trunc('month', s.sold_at)::date AS month,
        SUM(s.amount) AS revenue,
        COUNT(*) AS deals
    FROM sales s
    WHERE s.sold_at >= now() - interval '24 months'
    GROUP BY s.employee_id, date_trunc('month', s.sold_at)
),

monthly_stats AS (
    SELECT
        m.*,
        SUM(m.revenue) OVER w_running AS running_revenue,
        ROUND(
            100.0 * (m.revenue - LAG(m.revenue) OVER w_employee)
            / NULLIF(LAG(m.revenue) OVER w_employee, 0),
            1
        ) AS mom_growth_pct,
        AVG(m.revenue) OVER (
            PARTITION BY m.employee_id
            ORDER BY m.month
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS moving_avg_3m,
        RANK() OVER (
            PARTITION BY m.month
            ORDER BY m.revenue DESC
        ) AS month_rank
    FROM monthly m
    WINDOW
        w_employee AS (
            PARTITION BY m.employee_id
            ORDER BY m.month
        ),
        w_running AS (
            PARTITION BY m.employee_id
            ORDER BY m.month
            ROWS UNBOUNDED PRECEDING
        )
),

streaks AS (
    SELECT
        employee_id,
        MIN(month) AS streak_start,
        MAX(month) AS streak_end,
        COUNT(*) AS streak_len
    FROM (
        SELECT
            ms.employee_id,
            ms.month,
            ms.revenue,
            ms.moving_avg_3m,
            ROW_NUMBER() OVER (
                PARTITION BY ms.employee_id
                ORDER BY ms.month
            )
            - ROW_NUMBER() OVER (
                PARTITION BY ms.employee_id,
                (ms.revenue > ms.moving_avg_3m)
                ORDER BY ms.month
            ) AS island_id
        FROM monthly_stats ms
    ) islands
    WHERE revenue > moving_avg_3m
    GROUP BY employee_id, island_id
),

best_streaks AS (
    SELECT
        employee_id,
        MAX(streak_len) AS best_streak
    FROM streaks
    GROUP BY employee_id
),

subtree_revenue AS (
    SELECT
        mgr.id AS manager_id,
        SUM(m.revenue) AS team_revenue
    FROM org_tree mgr
    JOIN org_tree member
        ON mgr.id = ANY (member.path)
    JOIN monthly m
        ON m.employee_id = member.id
    GROUP BY mgr.id
),

employee_profile AS (
    SELECT
        t.id AS employee_id,
        t.full_path,
        tp.top_products
    FROM org_tree t
    LEFT JOIN LATERAL (
        SELECT
            jsonb_agg(
                jsonb_build_object(
                    'product', p.name,
                    'revenue', q.revenue
                )
                ORDER BY q.revenue DESC
            ) AS top_products
        FROM (
            SELECT
                s.product_id,
                SUM(s.amount) AS revenue
            FROM sales s
            WHERE s.employee_id = t.id
            GROUP BY s.product_id
            ORDER BY revenue DESC
            LIMIT 3
        ) q
        JOIN products p
            ON p.id = q.product_id
    ) tp ON TRUE
)

SELECT
    COALESCE(ep.full_path, '** ALL **') AS org_path,
    COALESCE(to_char(ms.month, 'YYYY-MM'), 'ALL') AS period,
    SUM(ms.revenue) AS revenue,

    CASE
        WHEN GROUPING(ep.full_path) = 0
        THEN MAX(sr.team_revenue)
    END AS team_revenue,

    CASE
        WHEN GROUPING(ep.full_path) = 0
        THEN MAX(bs.best_streak)
    END AS best_streak,

    CASE
        WHEN GROUPING(ep.full_path) = 0
        THEN (ARRAY_AGG(ep.top_products))[1]
    END AS top_products

FROM employee_profile ep
JOIN monthly_stats ms
    ON ms.employee_id = ep.employee_id
LEFT JOIN subtree_revenue sr
    ON sr.manager_id = ep.employee_id
LEFT JOIN best_streaks bs
    ON bs.employee_id = ep.employee_id

GROUP BY GROUPING SETS (
    (ep.full_path, ms.month),
    (ep.full_path),
    ()
)

HAVING SUM(ms.revenue) > 0

ORDER BY
    GROUPING(ep.full_path),
    org_path,
    period;
