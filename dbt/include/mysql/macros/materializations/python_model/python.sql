{% macro mysql__py_write_table(compiled_code, target_relation) %}
{#
    Generates the Python code that wraps the user's model function.
    This code:
    1. Creates a database session (SQLAlchemy engine or SparkSession)
    2. Provides a table-reading function for ref() and source()
    3. Calls the user's model(dbt, session) function
    4. Writes the returned DataFrame to the target table
#}

{% set submission_method = config.get('submission_method', 'pandas') %}

{% if submission_method == 'pyspark' %}
{{ mysql__py_write_table_pyspark(compiled_code, target_relation) }}
{% else %}
{{ mysql__py_write_table_pandas(compiled_code, target_relation) }}
{% endif %}

{% endmacro %}


{% macro mysql__py_write_table_pandas(compiled_code, target_relation) %}

{{ compiled_code }}

import pandas as pd
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus as _url_quote

# Build SQLAlchemy connection URL from dbt credentials
_mysql_user = _url_quote("{{ target.username }}")
_mysql_password = _url_quote("{{ target.password }}")
_mysql_host = "{{ target.server }}"
_mysql_port = {{ target.port or 3306 }}
_mysql_schema = "{{ target_relation.schema }}"

_connection_url = (
    f"mysql+mysqlconnector://{_mysql_user}:{_mysql_password}"
    f"@{_mysql_host}:{_mysql_port}/{_mysql_schema}"
)
_engine = create_engine(_connection_url)


def _read_table(identifier):
    """Read a MySQL table into a pandas DataFrame."""
    return pd.read_sql_table(identifier, _engine, schema=_mysql_schema)


# Instantiate dbt context object
dbt = dbtObj(_read_table)

# Execute the user's model function
df = model(dbt, _engine)

# Validate the result
if not isinstance(df, pd.DataFrame):
    raise TypeError(
        f"dbt Python model must return a pandas DataFrame, got {type(df).__name__}"
    )

# Write results to the target table
_target_table = "{{ target_relation.identifier }}"

df.to_sql(
    _target_table,
    _engine,
    schema=_mysql_schema,
    if_exists="replace",
    index=False,
    chunksize=10000,
    method="multi",
)

_engine.dispose()

{% endmacro %}


{% macro mysql__py_write_table_pyspark(compiled_code, target_relation) %}

{{ compiled_code }}

from pyspark.sql import SparkSession
import os

# Build JDBC connection properties
_mysql_user = "{{ target.username }}"
_mysql_password = "{{ target.password }}"
_mysql_host = "{{ target.server }}"
_mysql_port = {{ target.port or 3306 }}
_mysql_schema = "{{ target_relation.schema }}"

_jdbc_url = f"jdbc:mysql://{_mysql_host}:{_mysql_port}/{_mysql_schema}"
_jdbc_properties = {
    "user": _mysql_user,
    "password": _mysql_password,
    "driver": "com.mysql.cj.jdbc.Driver",
}

# Create Spark session
_spark_master = os.environ.get("SPARK_MASTER", "local[*]")
spark = (
    SparkSession.builder
    .appName("dbt-mysql-python-model")
    .master(_spark_master)
    .config("spark.jars.packages", "mysql:mysql-connector-java:8.0.33")
    .getOrCreate()
)


def _read_table(identifier):
    """Read a MySQL table into a Spark DataFrame."""
    return spark.read.jdbc(
        _jdbc_url, f"{_mysql_schema}.{identifier}", properties=_jdbc_properties
    )


# Instantiate dbt context object
dbt = dbtObj(_read_table)

# Execute the user's model function
df = model(dbt, spark)

# Handle pandas DataFrames returned in PySpark mode
_pd = None
try:
    import pandas as _pd_module
    _pd = _pd_module
except ImportError:
    pass

if _pd is not None and isinstance(df, _pd.DataFrame):
    df = spark.createDataFrame(df)

# Write results to the target table via JDBC
_target_table = "{{ target_relation.schema }}.{{ target_relation.identifier }}"

df.write.jdbc(
    _jdbc_url,
    _target_table,
    mode="overwrite",
    properties=_jdbc_properties,
)

spark.stop()

{% endmacro %}


{% macro mysql__resolve_model_name(input_model_name) %}
    {{ input_model_name | replace('`', '') }}
{% endmacro %}
