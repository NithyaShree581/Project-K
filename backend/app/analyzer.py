
import re


ERROR_PATTERNS = [
    {
        "pattern": r"ModuleNotFoundError|No module named",
        "category": "Dependency Error",
        "cause": "A required Python package is missing from the environment.",
        "solution": "Add the missing package to requirements.txt and install dependencies before running the pipeline."
    },
    {
        "pattern": r"ImportError",
        "category": "Import Error",
        "cause": "Python could not import a required module or object.",
        "solution": "Check the module name, package installation and import statements."
    },
    {
        "pattern": r"SyntaxError|IndentationError",
        "category": "Code Error",
        "cause": "The Python source code contains invalid syntax or indentation.",
        "solution": "Review the indicated file and line number and correct the syntax or indentation."
    },
    {
        "pattern": r"AssertionError|FAILED.*test",
        "category": "Test Failure",
        "cause": "One or more tests failed because the actual result did not match the expected result.",
        "solution": "Inspect the failed test, compare expected and actual outputs, and correct the implementation."
    },
    {
        "pattern": r"PermissionError|Permission denied",
        "category": "Permission Error",
        "cause": "The pipeline process does not have sufficient permission to access a resource.",
        "solution": "Check file permissions and the identity under which the pipeline executes."
    },
    {
        "pattern": r"Connection timed out|Connection refused|TimeoutError",
        "category": "Network Error",
        "cause": "The pipeline could not establish a connection to a required service.",
        "solution": "Check service availability, network connectivity, endpoint configuration and timeout settings."
    },
    {
        "pattern": r"No space left on device|Disk quota exceeded",
        "category": "Storage Error",
        "cause": "The environment has insufficient available storage.",
        "solution": "Free disk space, remove unnecessary build artifacts or increase available storage."
    },
    {
        "pattern": r"command not found|is not recognized as an internal or external command",
        "category": "Command Error",
        "cause": "A required command or executable is unavailable in the pipeline environment.",
        "solution": "Install the required tool and verify that it is available in the environment PATH."
    }
]


def extract_error_lines(log_text):
    lines = log_text.splitlines()

    error_lines = [
        line.strip()
        for line in lines
        if re.search(
            r"error|exception|failed|failure|traceback|fatal",
            line,
            re.IGNORECASE
        )
    ]

    return error_lines[:20]


def analyze_log(log_text):

    if not log_text.strip():
        return {
            "status": "analysis_failed",
            "message": "The uploaded log is empty."
        }

    for rule in ERROR_PATTERNS:
        match = re.search(
            rule["pattern"],
            log_text,
            re.IGNORECASE
        )

        if match:
            return {
                "status": "analysis_completed",
                "failure_category": rule["category"],
                "detected_error": match.group(0),
                "likely_root_cause": rule["cause"],
                "suggested_solution": rule["solution"],
                "matched_lines": extract_error_lines(log_text)
            }

    return {
        "status": "analysis_completed",
        "failure_category": "Unknown Error",
        "detected_error": "No known error pattern detected.",
        "likely_root_cause": "The analyzer could not identify the failure using its current rules.",
        "suggested_solution": "Review the complete pipeline log. More advanced analysis can be performed using the AI recommendation engine.",
        "matched_lines": extract_error_lines(log_text)
    }
