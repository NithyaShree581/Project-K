"""Conservative rule based CI log analyzer."""
import re

ERROR_PATTERNS = [
    (r"ModuleNotFoundError|No module named|Could not find a version that satisfies the requirement", "Dependency Error", "A required Python package is missing or unavailable.", "Add the package to requirements.txt and verify the configured package index."),
    (r"npm ERR! (?:code )?(?:E404|ETARGET|ENOTFOUND)|npm install.*(?:failed|error)|ERR_PNPM_FETCH", "Dependency Error", "npm could not resolve or download a dependency.", "Check package.json and lockfile consistency, registry access, and package versions."),
    (r"TS\d{4}:|error TS\d{4}", "TypeScript Error", "TypeScript reported a compilation or type-checking error.", "Use the reported file and line to correct the type or compilation issue."),
    (r"(?:failed to solve|docker build.*failed|COPY failed:|ERROR:.*dockerfile)", "Docker Build Error", "A Docker build step failed.", "Inspect the failing Dockerfile instruction, build context, and referenced files."),
    (r"manifest unknown|pull access denied|unable to pull image|failed to resolve reference", "Docker Image Error", "The image is unavailable or the registry denied access.", "Verify the image name and tag, then check registry authentication and permissions."),
    (r"Authentication failed|Permission denied \(publickey\)|could not read Username|Invalid username or password", "Git Authentication Error", "Git authentication failed for the remote repository.", "Check the configured CI credential, its permissions, and the remote URL."),
    (r"CONFLICT \(.*\)|Automatic merge failed|merge conflict|<<<<<<< .*", "Git Merge Conflict", "Git could not apply changes because files conflict.", "Resolve the conflict markers and commit the resolved files."),
    (r"(?:environment variable|env var).*(?:not set|missing|undefined)|(?:KeyError|UndefinedError):? ['\"]?[A-Z][A-Z0-9_]{2,}['\"]?|\b(?:DATABASE_URL|DB_HOST|DB_PASSWORD|API_KEY|SECRET_KEY|TOKEN|CI_TOKEN)\b.*(?:not set|missing|undefined)", "Configuration Error", "A required environment setting is missing.", "Define the required variable in the CI secret or environment configuration."),
    (r"could not connect to server|connection to .* failed|database.*(?:connection refused|unavailable)|OperationalError.*(?:connect|database)", "Database Connection Error", "The pipeline could not connect to its database.", "Check database availability, host, port, credentials, and network access."),
    (r"Address already in use|Only one usage of each socket address", "Port Conflict", "Another process is already listening on the requested port.", "Stop the conflicting process or configure a free port."),
    (r"AssertionError|FAILED(?:\s+[^\n]*)?::|test .* failed|Tests? failed", "Test Failure", "One or more tests failed.", "Inspect the failing test output and compare actual behavior with expected behavior."),
    (r"PermissionError|Permission denied", "Permission Error", "The pipeline process cannot access a required resource.", "Check file or service permissions for the identity used by the pipeline."),
    (r"OutOfMemoryError|MemoryError|Java heap space|Killed process .* out of memory", "Memory Error", "The job exceeded its available memory.", "Reduce build or test memory use, or allocate more memory to the runner."),
    (r"No space left on device|Disk quota exceeded", "Storage Error", "The runner has insufficient disk space.", "Remove unused artifacts or increase the runner's available disk space."),
    (r"Connection timed out|Connection refused|TimeoutError|Temporary failure in name resolution|Network is unreachable", "Network Error", "A required network connection failed.", "Check endpoint availability, DNS, firewall rules, and timeout settings."),
    (r"(?:invalid|failed to parse|unexpected token).*?(?:yaml|yml|json|toml)|YAML(?:Exception|SyntaxError)|JSONDecodeError", "Configuration Error", "A configuration file is malformed or invalid.", "Validate the file syntax and schema using the tool that consumes it."),
    (r"command not found|is not recognized as an internal or external command", "Command Error", "A required command is unavailable in the runner environment.", "Install the tool and verify that it is available on PATH."),
    (r"SyntaxError|IndentationError", "Code Error", "The Python source contains invalid syntax or indentation.", "Correct the indicated source line and rerun the pipeline."),
    (r"ImportError", "Import Error", "Python could not import a required module or object.", "Check package installation, module names, and import statements."),
]

ERROR_LINE = re.compile(r"error|exception|failed|failure|traceback|fatal|denied|conflict", re.I)

def extract_error_lines(log_text: str, limit: int = 20) -> list[str]:
    return [line.strip()[:1000] for line in log_text.splitlines() if ERROR_LINE.search(line)][:limit]

def analyze_log(log_text: str) -> dict:
    if not log_text.strip():
        return {"status": "analysis_failed", "message": "The uploaded log is empty."}
    lines = extract_error_lines(log_text)
    for pattern, category, cause, solution in ERROR_PATTERNS:
        match = re.search(pattern, log_text, re.I)
        if match:
            return {"status": "analysis_completed", "failure_category": category,
                    "detected_error": match.group(0)[:300], "likely_root_cause": cause,
                    "suggested_solution": [solution], "confidence": 0.88,
                    "analysis_source": "rules", "matched_lines": lines, "sufficient": True}
    return {"status": "analysis_completed", "failure_category": "Unknown Error",
            "detected_error": "No known error pattern detected.",
            "likely_root_cause": "The rule-based analyzer could not confidently identify the cause.",
            "suggested_solution": ["Review the relevant pipeline output and environment configuration."],
            "confidence": 0.0, "analysis_source": "rules", "matched_lines": lines, "sufficient": False}
