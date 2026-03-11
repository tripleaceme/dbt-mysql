import unittest
from unittest import mock
import os
import tempfile

from dbt.adapters.mysql.python_submissions import (
    MySQLPandasPythonJobHelper,
    MySQLPySparkPythonJobHelper,
)


class TestMySQLPandasPythonJobHelper(unittest.TestCase):
    def setUp(self):
        self.parsed_model = {
            "alias": "test_model",
            "schema": "test_schema",
            "config": {"timeout": 60},
        }
        self.credentials = mock.MagicMock()
        self.credentials.server = "localhost"
        self.credentials.port = 3306
        self.credentials.username = "test_user"
        self.credentials.password = "test_pass"
        self.credentials.schema = "test_schema"

    def test_init(self):
        helper = MySQLPandasPythonJobHelper(
            self.parsed_model, self.credentials
        )
        self.assertEqual(helper.parsed_model, self.parsed_model)
        self.assertEqual(helper.credentials, self.credentials)

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_success(self, mock_run):
        mock_run.return_value = mock.MagicMock(
            returncode=0, stdout="Success", stderr=""
        )

        helper = MySQLPandasPythonJobHelper(
            self.parsed_model, self.credentials
        )
        result = helper.submit("print('hello')")

        self.assertEqual(result, 0)
        mock_run.assert_called_once()

        # Verify the temp file was cleaned up
        call_args = mock_run.call_args
        tmp_path = call_args[0][0][1]
        self.assertFalse(os.path.exists(tmp_path))

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_failure(self, mock_run):
        mock_run.return_value = mock.MagicMock(
            returncode=1, stdout="", stderr="ImportError: No module named 'pandas'"
        )

        helper = MySQLPandasPythonJobHelper(
            self.parsed_model, self.credentials
        )
        with self.assertRaises(RuntimeError) as ctx:
            helper.submit("import pandas")

        self.assertIn("Python model execution failed", str(ctx.exception))
        self.assertIn("ImportError", str(ctx.exception))

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="python", timeout=60)

        helper = MySQLPandasPythonJobHelper(
            self.parsed_model, self.credentials
        )
        with self.assertRaises(subprocess.TimeoutExpired):
            helper.submit("import time; time.sleep(999)")

    def test_submit_uses_config_timeout(self):
        self.parsed_model["config"]["timeout"] = 120
        helper = MySQLPandasPythonJobHelper(
            self.parsed_model, self.credentials
        )

        with mock.patch(
            "dbt.adapters.mysql.python_submissions.subprocess.run"
        ) as mock_run:
            mock_run.return_value = mock.MagicMock(
                returncode=0, stdout="", stderr=""
            )
            helper.submit("print('test')")

            call_kwargs = mock_run.call_args[1]
            self.assertEqual(call_kwargs["timeout"], 120)


class TestMySQLPySparkPythonJobHelper(unittest.TestCase):
    def setUp(self):
        self.parsed_model = {
            "alias": "test_model",
            "schema": "test_schema",
            "config": {"timeout": 600},
        }
        self.credentials = mock.MagicMock()

    def test_init(self):
        helper = MySQLPySparkPythonJobHelper(
            self.parsed_model, self.credentials
        )
        self.assertEqual(helper.parsed_model, self.parsed_model)
        self.assertEqual(helper.credentials, self.credentials)

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_success(self, mock_run):
        mock_run.return_value = mock.MagicMock(
            returncode=0, stdout="", stderr=""
        )

        helper = MySQLPySparkPythonJobHelper(
            self.parsed_model, self.credentials
        )
        result = helper.submit("print('spark')")

        self.assertEqual(result, 0)
        mock_run.assert_called_once()

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_with_spark_master_config(self, mock_run):
        self.parsed_model["config"]["spark_master"] = "spark://master:7077"
        mock_run.return_value = mock.MagicMock(
            returncode=0, stdout="", stderr=""
        )

        helper = MySQLPySparkPythonJobHelper(
            self.parsed_model, self.credentials
        )
        helper.submit("print('spark')")

        call_kwargs = mock_run.call_args[1]
        self.assertEqual(
            call_kwargs["env"]["SPARK_MASTER"], "spark://master:7077"
        )

    @mock.patch("dbt.adapters.mysql.python_submissions.subprocess.run")
    def test_submit_failure(self, mock_run):
        mock_run.return_value = mock.MagicMock(
            returncode=1, stdout="", stderr="Error in PySpark"
        )

        helper = MySQLPySparkPythonJobHelper(
            self.parsed_model, self.credentials
        )
        with self.assertRaises(RuntimeError) as ctx:
            helper.submit("bad code")

        self.assertIn("PySpark model execution failed", str(ctx.exception))


class TestMySQLAdapterPythonProperties(unittest.TestCase):
    """Test that MySQLAdapter exposes the correct Python model properties."""

    def test_adapter_has_python_submission_helpers(self):
        from dbt.adapters.mysql.impl import MySQLAdapter

        # Verify the class has the property defined
        self.assertTrue(
            hasattr(MySQLAdapter, "python_submission_helpers")
        )

    def test_adapter_has_default_python_submission_method(self):
        from dbt.adapters.mysql.impl import MySQLAdapter

        self.assertTrue(
            hasattr(MySQLAdapter, "default_python_submission_method")
        )


import subprocess

if __name__ == "__main__":
    unittest.main()
