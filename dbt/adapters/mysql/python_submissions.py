import subprocess
import sys
import tempfile
import os
from typing import Any, Dict

from dbt.adapters.base import PythonJobHelper
from dbt.events import AdapterLogger

logger = AdapterLogger("mysql")


class MySQLPandasPythonJobHelper(PythonJobHelper):
    """Executes dbt Python models locally using pandas + SQLAlchemy.

    The compiled Python code is written to a temp file and executed
    in a subprocess. The code itself handles reading from and writing
    to MySQL via SQLAlchemy (connection details are injected at compile
    time by the py_write_table macro).
    """

    def __init__(self, parsed_model: Dict, credentials: Any) -> None:
        self.parsed_model = parsed_model
        self.credentials = credentials

    def submit(self, compiled_code: str) -> Any:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False
        ) as f:
            f.write(compiled_code)
            tmp_path = f.name

        try:
            logger.debug("Executing Python model via pandas submission method")
            result = subprocess.run(
                [sys.executable, tmp_path],
                capture_output=True,
                text=True,
                timeout=self.parsed_model.get("config", {}).get(
                    "timeout", 300
                ),
            )

            if result.returncode != 0:
                raise RuntimeError(
                    f"Python model execution failed:\n"
                    f"STDOUT:\n{result.stdout}\n"
                    f"STDERR:\n{result.stderr}"
                )

            if result.stdout:
                logger.debug("Python model output:\n{}", result.stdout)

            return result.returncode

        finally:
            os.unlink(tmp_path)


class MySQLPySparkPythonJobHelper(PythonJobHelper):
    """Executes dbt Python models locally using PySpark + JDBC.

    The compiled Python code is written to a temp file and executed
    in a subprocess. The code uses PySpark's JDBC connector to read
    from and write to MySQL (connection details are injected at compile
    time by the py_write_table macro).
    """

    def __init__(self, parsed_model: Dict, credentials: Any) -> None:
        self.parsed_model = parsed_model
        self.credentials = credentials

    def submit(self, compiled_code: str) -> Any:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False
        ) as f:
            f.write(compiled_code)
            tmp_path = f.name

        try:
            logger.debug("Executing Python model via pyspark submission method")

            env = os.environ.copy()
            # Allow user to configure Spark via environment variables
            spark_config = self.parsed_model.get("config", {})
            if spark_config.get("spark_master"):
                env["SPARK_MASTER"] = spark_config["spark_master"]

            result = subprocess.run(
                [sys.executable, tmp_path],
                capture_output=True,
                text=True,
                env=env,
                timeout=spark_config.get("timeout", 600),
            )

            if result.returncode != 0:
                raise RuntimeError(
                    f"PySpark model execution failed:\n"
                    f"STDOUT:\n{result.stdout}\n"
                    f"STDERR:\n{result.stderr}"
                )

            if result.stdout:
                logger.debug("PySpark model output:\n{}", result.stdout)

            return result.returncode

        finally:
            os.unlink(tmp_path)
