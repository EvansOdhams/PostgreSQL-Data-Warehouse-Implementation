import json
import io
from datetime import datetime

import pandas as pd
import psycopg2
from sqlalchemy import create_engine, text
import streamlit as st
import plotly.express as px


st.set_page_config(
    page_title="Retail Sales Data Warehouse",
    page_icon="📊",
    layout="wide",
)


@st.cache_resource
def get_engine():
    """
    Create a SQLAlchemy engine using the Supabase connection pooler URL.

    Set DATABASE_URL in .streamlit/secrets.toml, for example:
    DATABASE_URL = "postgresql://postgres.[REF]:[PWD]@aws-1-eu-north-1.pooler.supabase.com:6543/postgres"
    """
    db_url = st.secrets["DATABASE_URL"]
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"connect_timeout": 15},
    )
    return engine


def get_connection():
    """
    Create a new psycopg2 connection.

    NOTE: We do NOT cache this, because cached connections can be closed
    between reruns, which causes `psycopg2.InterfaceError: connection already closed`.
    """
    db_url = st.secrets["DATABASE_URL"]
    return psycopg2.connect(db_url, connect_timeout=15)


def run_query_df(sql: str, params=None) -> pd.DataFrame:
    """Run a SQL query and return a DataFrame."""
    engine = get_engine()
    with engine.connect() as conn:
        if params:
            df = pd.read_sql(text(sql), conn, params=params)
        else:
            df = pd.read_sql(text(sql), conn)
    return df


def run_execute(sql: str, params=None):
    """Run a SQL command (no result)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(sql, params or {})
    conn.commit()
    cur.close()


EDITABLE_TABLES = {
    "customer_dim_star": "Star • Customer Dimension",
    "product_dim_star": "Star • Product Dimension",
    "time_dim_star": "Star • Time Dimension",
    "store_dim_star": "Star • Store Dimension",
    "sales_fact_star": "Star • Sales Fact",
    "customer_dim_snowflake": "Snowflake • Customer Dimension",
    "product_dim_snowflake": "Snowflake • Product Dimension",
    "time_dim_snowflake": "Snowflake • Time Dimension",
    "store_dim_snowflake": "Snowflake • Store Dimension",
    "sales_fact_snowflake": "Snowflake • Sales Fact",
}


def get_table_columns(table_name: str) -> list[dict]:
    """Return metadata for the specified table."""
    sql = """
        SELECT column_name,
               data_type,
               is_nullable = 'YES' AS is_nullable,
               column_default
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = :table_name
        ORDER BY ordinal_position;
    """
    df = run_query_df(sql, {"table_name": table_name})
    return df.to_dict("records")


def is_auto_increment(column_default: str | None) -> bool:
    if column_default is None:
        return False
    return "nextval" in column_default


def parse_input_value(raw: str, data_type: str):
    if raw is None or raw == "":
        return None
    dt = data_type.lower()
    try:
        if "int" in dt:
            return int(raw)
        if dt in {"numeric", "decimal", "double precision", "real"} or "numeric" in dt:
            return float(raw)
        if dt in {"boolean", "bool"}:
            return raw.lower() in {"true", "t", "1", "yes"}
        # Dates / timestamps can be passed as ISO strings
        return raw
    except ValueError:
        raise ValueError(f"Value '{raw}' is not valid for data type '{data_type}'")


st.sidebar.title("📦 Data Warehouse App")
st.sidebar.markdown("**Retail Sales – Star & Snowflake Schemas**")

page = st.sidebar.radio(
    "Navigate",
    [
        "Overview",
        "Schema Browser",
        "Star Schema Analytics",
        "Snowflake Schema Analytics",
        "ETL & Automation",
    ],
)

st.sidebar.markdown("---")
st.sidebar.markdown("**Database**: Supabase PostgreSQL")
st.sidebar.markdown("**Client**: Streamlit")


if page == "Overview":
    st.title("📊 Retail Sales Data Warehouse – Overview")
    st.markdown("---")

    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("Project Description")
        st.write(
            """
            This Streamlit app sits on top of a PostgreSQL data warehouse implemented on Supabase,
            as part of the **Module 2: Data Warehousing** mini project.

            It exposes two schema designs:

            - **Star Schema**: denormalized for fast analytical queries.
            - **Snowflake Schema**: normalized with lookup tables for better data integrity.
            """
        )

        st.subheader("Assignment Mapping")
        st.write(
            """
            This app demonstrates that the assignment requirements are met:

            - PostgreSQL database created with required tables  
            - Tables populated with additional rows  
            - Database design (schema & tables) visible through this UI  
            - Analytical queries available for interaction  
            - Data export to support PDF documentation  
            """
        )

    with col2:
        st.subheader("Connection Status")
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT version();")
            version = cur.fetchone()[0][:80] + "..."
            cur.execute(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = 'public';"
            )
            table_count = cur.fetchone()[0]
            cur.close()
            conn.close()

            st.success("Connected to Supabase PostgreSQL ✅")
            st.write(f"**PostgreSQL version:** `{version}`")
            st.write(f"**Public tables:** `{table_count}`")
        except Exception as e:
            st.error("Connection failed ❌")
            st.code(str(e))

    st.markdown("---")
    st.subheader("Quick Start")
    st.write(
        """
        - Use **Schema Browser** to explore all tables and their data.  
        - Use **Star Schema Analytics** and **Snowflake Schema Analytics** to run OLAP-style queries.  
        - Use **ETL & Automation** to verify schema summary and export a JSON snapshot.  
        """
    )


elif page == "Schema Browser":
    st.title("🗂 Schema Browser")
    st.markdown("---")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name;
        """
    )
    tables = [r[0] for r in cur.fetchall()]

    table_info = []
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t};")
        count = cur.fetchone()[0]
        table_info.append({"table_name": t, "row_count": count})

    cur.close()
    conn.close()

    df_tables = pd.DataFrame(table_info)

    col1, col2 = st.columns([1.5, 2])

    with col1:
        st.subheader("All Public Tables")
        st.dataframe(df_tables, use_container_width=True, hide_index=True)

        st.markdown("**Legend:**")
        st.markdown(
            """
            - `*_star` → Star schema (denormalized)  
            - `*_snowflake` and lookup tables → Snowflake schema  
            """
        )

        selected_table = st.selectbox("Select a table:", options=tables)
        limit = st.slider("Rows to display", 5, 100, 20)

    with col2:
        st.subheader(f"📄 Data Preview: `{selected_table}`")
        try:
            df_preview = run_query_df(
                f"SELECT * FROM {selected_table} ORDER BY 1 LIMIT :limit;",
                {"limit": limit},
            )
            st.dataframe(df_preview, use_container_width=True)

            st.download_button(
                "Download CSV",
                data=df_preview.to_csv(index=False),
                file_name=f"{selected_table}.csv",
                mime="text/csv",
            )
        except Exception as e:
            st.error("Error loading table.")
            st.code(str(e))


elif page == "Star Schema Analytics":
    st.title("🌟 Star Schema Analytics")
    st.markdown("---")

    engine = get_engine()

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Revenue by Store",
            "Sales by Product Category",
            "Revenue by County",
            "Sales by Quarter",
        ]
    )

    with tab1:
        st.subheader("1. Total Revenue by Store")
        query = """
            SELECT s.store_name, s.location,
                   SUM(f.revenue) AS total_revenue,
                   COUNT(*) AS transaction_count
            FROM sales_fact_star f
            JOIN store_dim_star s ON f.store_id = s.store_id
            GROUP BY s.store_id, s.store_name, s.location
            ORDER BY total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        col1, col2 = st.columns([3, 2])
        with col1:
            fig = px.bar(
                df,
                x="store_name",
                y="total_revenue",
                color="total_revenue",
                labels={"store_name": "Store", "total_revenue": "Total Revenue"},
                title="Total Revenue by Store",
            )
            fig.update_layout(xaxis_title="Store", yaxis_title="Revenue")
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            st.write("**Data**")
            st.dataframe(df, use_container_width=True)

    with tab2:
        st.subheader("2. Sales by Product Category")
        query = """
            SELECT p.category,
                   COUNT(*) AS transaction_count,
                   SUM(f.units_sold) AS total_units,
                   SUM(f.revenue) AS total_revenue
            FROM sales_fact_star f
            JOIN product_dim_star p ON f.product_id = p.product_id
            GROUP BY p.category
            ORDER BY total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        col1, col2 = st.columns([2, 2])
        with col1:
            fig = px.pie(
                df,
                names="category",
                values="total_revenue",
                title="Revenue Distribution by Category",
            )
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            st.write("**Data**")
            st.dataframe(df, use_container_width=True)

    with tab3:
        st.subheader("3. Revenue by County")
        query = """
            SELECT c.county,
                   SUM(f.revenue) AS total_revenue,
                   COUNT(*) AS transaction_count
            FROM sales_fact_star f
            JOIN customer_dim_star c ON f.customer_id = c.customer_id
            GROUP BY c.county
            ORDER BY total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.bar(
            df,
            x="county",
            y="total_revenue",
            text="transaction_count",
            labels={"county": "County", "total_revenue": "Total Revenue"},
            title="Revenue by County",
        )
        fig.update_traces(textposition="outside")
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)

    with tab4:
        st.subheader("4. Sales by Quarter")
        query = """
            SELECT t.quarter,
                   t.year,
                   COUNT(*) AS transaction_count,
                   SUM(f.revenue) AS total_revenue
            FROM sales_fact_star f
            JOIN time_dim_star t ON f.time_id = t.time_id
            GROUP BY t.quarter, t.year
            ORDER BY t.year, t.quarter;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.line(
            df,
            x="quarter",
            y="total_revenue",
            color="year",
            markers=True,
            labels={"quarter": "Quarter", "total_revenue": "Total Revenue"},
            title="Sales by Quarter",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)


elif page == "Snowflake Schema Analytics":
    st.title("❄️ Snowflake Schema Analytics")
    st.markdown("---")

    engine = get_engine()

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Revenue by Store (with County)",
            "Sales by Category & Brand",
            "Revenue by Age Group & Gender",
            "Sales by Quarter & Month",
        ]
    )

    with tab1:
        st.subheader("1. Total Revenue by Store (with County)")
        query = """
            SELECT s.store_name,
                   t.town_name,
                   co.county_name,
                   SUM(f.revenue) AS total_revenue
            FROM sales_fact_snowflake f
            JOIN store_dim_snowflake s ON f.store_id = s.store_id
            JOIN town_dim t ON s.town_id = t.town_id
            JOIN county_dim co ON t.county_id = co.county_id
            GROUP BY s.store_id, s.store_name, t.town_name, co.county_name
            ORDER BY total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.bar(
            df,
            x="store_name",
            y="total_revenue",
            color="county_name",
            barmode="group",
            labels={
                "store_name": "Store",
                "total_revenue": "Total Revenue",
                "county_name": "County",
            },
            title="Total Revenue by Store and County",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)

    with tab2:
        st.subheader("2. Sales by Product Category and Brand")
        query = """
            SELECT cat.category,
                   b.brand,
                   COUNT(*) AS transaction_count,
                   SUM(f.units_sold) AS total_units,
                   SUM(f.revenue) AS total_revenue
            FROM sales_fact_snowflake f
            JOIN product_dim_snowflake p ON f.product_id = p.product_id
            JOIN category_dim cat ON p.category_id = cat.category_id
            JOIN brand_dim b ON p.brand_id = b.brand_id
            GROUP BY cat.category, b.brand
            ORDER BY cat.category, total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.bar(
            df,
            x="brand",
            y="total_revenue",
            color="category",
            facet_col="category",
            labels={"brand": "Brand", "total_revenue": "Total Revenue"},
            title="Revenue by Category and Brand",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)

    with tab3:
        st.subheader("3. Revenue by Age Group and Gender")
        query = """
            SELECT ag.age_group,
                   g.gender,
                   SUM(f.revenue) AS total_revenue,
                   COUNT(*) AS transaction_count
            FROM sales_fact_snowflake f
            JOIN customer_dim_snowflake c ON f.customer_id = c.customer_id
            JOIN age_group_dim ag ON c.age_group_id = ag.age_group_id
            JOIN gender_dim g ON c.gender_id = g.gender_id
            GROUP BY ag.age_group, g.gender
            ORDER BY ag.age_group, total_revenue DESC;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.bar(
            df,
            x="age_group",
            y="total_revenue",
            color="gender",
            barmode="group",
            labels={"age_group": "Age Group", "total_revenue": "Total Revenue"},
            title="Revenue by Age Group and Gender",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)

    with tab4:
        st.subheader("4. Sales by Quarter and Month")
        query = """
            SELECT q.quarter,
                   m.month,
                   t.year,
                   COUNT(*) AS transaction_count,
                   SUM(f.revenue) AS total_revenue
            FROM sales_fact_snowflake f
            JOIN time_dim_snowflake t ON f.time_id = t.time_id
            JOIN quarter_dim q ON t.quarter_id = q.quarter_id
            JOIN month_dim m ON t.month_id = m.month_id
            GROUP BY q.quarter, m.month, t.year, m.month_id
            ORDER BY t.year, q.quarter, m.month_id;
        """
        df = pd.read_sql(text(query), engine)

        fig = px.line(
            df,
            x="month",
            y="total_revenue",
            color="quarter",
            line_group="year",
            markers=True,
            labels={"month": "Month", "total_revenue": "Total Revenue"},
            title="Revenue by Quarter and Month",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.write("**Data**")
        st.dataframe(df, use_container_width=True)


elif page == "ETL & Automation":
    st.title("⚙️ ETL & Automation")
    st.markdown("---")

    st.subheader("1. Schema & Row Count Summary")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name;
        """
    )
    tables = [r[0] for r in cur.fetchall()]

    table_info = []
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t};")
        count = cur.fetchone()[0]
        table_info.append({"table_name": t, "row_count": count})

    cur.close()
    conn.close()

    df_tables = pd.DataFrame(table_info)

    col1, col2 = st.columns([1.5, 1])

    with col1:
        st.write("Screenshot this table for your assignment PDF.")
        st.dataframe(df_tables, use_container_width=True, hide_index=True)

    with col2:
        total_tables = len(df_tables)
        total_rows = int(df_tables["row_count"].sum())
        st.metric("Total Tables", total_tables)
        st.metric("Total Rows (all tables)", total_rows)

        star_tables = [t for t in tables if "star" in t]
        snowflake_tables = [
            t
            for t in tables
            if "snowflake" in t
            or t
            in [
                "age_group_dim",
                "gender_dim",
                "county_dim",
                "town_dim",
                "category_dim",
                "brand_dim",
                "quarter_dim",
                "month_dim",
                "manager_dim",
            ]
        ]

        st.markdown("**Star Schema Tables:**")
        st.write(", ".join(star_tables))

        st.markdown("**Snowflake & Lookup Tables:**")
        st.write(", ".join(snowflake_tables))

    st.markdown("---")
    st.subheader("2. Export Data Snapshot (JSON)")
    st.write(
        """
        This recreates the `database_export.json` export:
        it takes sample rows from the main star and snowflake tables
        and packages them into a downloadable JSON file.
        """
    )

    if st.button("Generate JSON Export"):
        engine = get_engine()

        star_tables = [
            "customer_dim_star",
            "product_dim_star",
            "time_dim_star",
            "store_dim_star",
            "sales_fact_star",
        ]
        snowflake_tables = [
            "customer_dim_snowflake",
            "product_dim_snowflake",
            "time_dim_snowflake",
            "store_dim_snowflake",
            "sales_fact_snowflake",
        ]

        pk_map = {
            "customer_dim_star": "customer_id",
            "product_dim_star": "product_id",
            "time_dim_star": "time_id",
            "store_dim_star": "store_id",
            "sales_fact_star": "transaction_id",
            "customer_dim_snowflake": "customer_id",
            "product_dim_snowflake": "product_id",
            "time_dim_snowflake": "time_id",
            "store_dim_snowflake": "store_id",
            "sales_fact_snowflake": "transaction_id",
        }

        tables_info = {}

        for t in star_tables + snowflake_tables:
            order_col = pk_map.get(t)
            if order_col:
                df = pd.read_sql(
                    text(f"SELECT * FROM {t} ORDER BY {order_col} LIMIT 20;"),
                    engine,
                )
            else:
                df = pd.read_sql(text(f"SELECT * FROM {t} LIMIT 20;"), engine)
            tables_info[t] = df.to_dict(orient="records")

        export_str = json.dumps(tables_info, indent=2, default=str)
        buf = io.StringIO(export_str)

        st.success("Export generated successfully ✅")
        st.download_button(
            "Download JSON export",
            data=buf.getvalue(),
            file_name=f"database_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            mime="application/json",
        )

    st.markdown("---")
    st.subheader("3. Data Management (Insert / Delete)")
    mgmt_tab_add, mgmt_tab_delete = st.tabs(["Add Record", "Delete Record"])

    with mgmt_tab_add:
        add_table = st.selectbox(
            "Target table",
            options=sorted(EDITABLE_TABLES.keys()),
            format_func=lambda t: EDITABLE_TABLES[t],
            key="add_table_select",
        )
        add_columns = get_table_columns(add_table)
        insertable_cols = [
            col for col in add_columns if not is_auto_increment(col["column_default"])
        ]

        if not insertable_cols:
            st.info("No editable columns were detected for this table.")
        else:
            with st.form(key="add_record_form"):
                st.write("Provide values for the columns below (leave blank for NULL).")
                user_inputs = {}
                for col in insertable_cols:
                    label = f"{col['column_name']} ({col['data_type']})"
                    user_inputs[col["column_name"]] = st.text_input(label)

                submitted = st.form_submit_button("Insert Record")
                if submitted:
                    try:
                        columns = []
                        values = []
                        placeholders = []
                        for col in insertable_cols:
                            value = parse_input_value(
                                user_inputs[col["column_name"]], col["data_type"]
                            )
                            if value is None and not col["is_nullable"]:
                                raise ValueError(
                                    f"Column '{col['column_name']}' cannot be NULL."
                                )
                            columns.append(col["column_name"])
                            values.append(value)
                            placeholders.append("%s")

                        sql = f"INSERT INTO {add_table} ({', '.join(columns)}) VALUES ({', '.join(placeholders)})"
                        conn = get_connection()
                        cur = conn.cursor()
                        cur.execute(sql, values)
                        conn.commit()
                        cur.close()
                        conn.close()
                        st.success("Record inserted successfully ✅")
                    except Exception as exc:
                        st.error("Failed to insert record.")
                        st.code(str(exc))

    with mgmt_tab_delete:
        del_table = st.selectbox(
            "Table",
            options=sorted(EDITABLE_TABLES.keys()),
            format_func=lambda t: EDITABLE_TABLES[t],
            key="delete_table_select",
        )
        del_columns = get_table_columns(del_table)
        column_names = [col["column_name"] for col in del_columns]
        del_column = st.selectbox("Filter column", options=column_names)
        del_value_raw = st.text_input("Value to match (exact)")

        with st.form(key="delete_record_form"):
            confirm = st.form_submit_button("Delete Matching Rows")
            if confirm:
                if del_value_raw.strip() == "":
                    st.warning("Please provide a value to delete.")
                else:
                    col_meta = next(
                        (col for col in del_columns if col["column_name"] == del_column),
                        None,
                    )
                    try:
                        parsed_value = parse_input_value(
                            del_value_raw, col_meta["data_type"]
                        )
                        conn = get_connection()
                        cur = conn.cursor()
                        sql = f"DELETE FROM {del_table} WHERE {del_column} = %s"
                        cur.execute(sql, (parsed_value,))
                        affected = cur.rowcount
                        conn.commit()
                        cur.close()
                        conn.close()
                        st.success(f"Deleted {affected} row(s).")
                    except Exception as exc:
                        st.error("Failed to delete rows.")
                        st.code(str(exc))

    st.markdown("---")
    st.subheader("4. Transformation Utilities")
    st.write(
        """
        Use these predefined data transformation routines to keep the warehouse clean.
        """
    )

    transformation = st.selectbox(
        "Select a transformation",
        options=[
            "Clamp discounts between 0.00 and 0.50 (both fact tables)",
            "Recalculate revenue using product price × units × (1 - discount) for star fact",
        ],
    )

    if st.button("Run Transformation"):
        try:
            if transformation.startswith("Clamp discounts"):
                run_execute(
                    """
                    UPDATE sales_fact_star
                    SET discount = LEAST(GREATEST(discount, 0), 0.5);
                    """
                )
                run_execute(
                    """
                    UPDATE sales_fact_snowflake
                    SET discount = LEAST(GREATEST(discount, 0), 0.5);
                    """
                )
                st.success("Discounts clamped successfully in both fact tables.")
            elif transformation.startswith("Recalculate revenue"):
                run_execute(
                    """
                    UPDATE sales_fact_star AS f
                    SET revenue = (p.price * f.units_sold) * (1 - COALESCE(f.discount, 0))
                    FROM product_dim_star AS p
                    WHERE f.product_id = p.product_id;
                    """
                )
                st.success("Revenue recalculated for star fact table.")
        except Exception as exc:
            st.error("Transformation failed.")
            st.code(str(exc))

    st.markdown("---")
    st.subheader("5. Documentation Tips")
    st.write(
        """
        - Use this page for screenshots of schema summary and export.  
        - Use **Schema Browser** to capture individual-table screenshots.  
        - Use the analytics pages for charts and query result screenshots.  
        """
    )


st.markdown("---")
st.caption("Data Warehouse Mini Project • PostgreSQL + Supabase + Streamlit")


