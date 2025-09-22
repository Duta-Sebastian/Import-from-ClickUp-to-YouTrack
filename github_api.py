import logging
import time
from typing import Optional

import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class GitHubAPI:
    """GitHub API client for retrieving repository information."""

    def __init__(self, token: str):
        self.token = token
        self.base_url = "https://api.github.com"
        self.headers = {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github.v3+json"
        }

    def _make_request(self, url: str, params: Optional[dict] = None, max_retries: int = 5) -> requests.Response:
        """Make a request to GitHub API with error handling, rate limiting, and retry logic."""
        for attempt in range(max_retries):
            try:
                response = requests.get(url, headers=self.headers, params=params, timeout=30)

                if response.status_code == 200:
                    return response

                if response.status_code == 403:
                    if 'rate limit' in response.text.lower():
                        reset_time = int(response.headers.get('X-RateLimit-Reset', 0))
                        current_time = int(time.time())
                        wait_time = max(reset_time - current_time + 10, 60)  # Add 10s buffer

                        logger.warning(
                            f"Rate limit exceeded. Waiting {wait_time} seconds... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                        continue
                    else:
                        response.raise_for_status()

                if 500 <= response.status_code < 600:
                    wait_time = min(2 ** attempt, 60)
                    logger.warning(
                        f"Server error {response.status_code}. Retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                    time.sleep(wait_time)
                    continue

                if 400 <= response.status_code < 500:
                    response.raise_for_status()

                response.raise_for_status()
                return response

            except requests.exceptions.Timeout:
                wait_time = min(2 ** attempt, 30)
                logger.warning(f"Request timeout. Retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                if attempt < max_retries - 1:
                    time.sleep(wait_time)
                continue

            except requests.exceptions.ConnectionError:
                wait_time = min(2 ** attempt, 30)
                logger.warning(f"Connection error. Retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                if attempt < max_retries - 1:
                    time.sleep(wait_time)
                continue

            except requests.exceptions.RequestException as e:
                logger.error(f"Request failed permanently: {e}")
                raise

        logger.error(f"Request failed after {max_retries} attempts: {url}")
        raise requests.exceptions.RequestException(f"Failed to complete request after {max_retries} attempts")



    def get_all_repositories(self) -> list[str]:
        """
        Get all repositories for a specific token.

        Returns:
              List of repository names: list[str]
        """
        repositories = []
        page = 1
        per_page = 100

        logger.info("Fetching repositories...")

        while True:
            url = f"{self.base_url}/user/repos"
            params = {
                "page": page,
                "per_page": per_page,
                "sort": "updated",
                "direction": "desc"
            }

            response = self._make_request(url, params)
            repos = response.json()

            if not repos:
                break

            repo_names = [repo['full_name'] for repo in repos]
            repositories.extend(repo_names)

            logger.info(f"Fetched page {page}: {len(repo_names)} repositories")
            page += 1

            time.sleep(0.1)

        logger.info(f"Total repositories found: {len(repositories)}")
        return repositories

    def get_issues_for_repository(self, repository_full_name: str, state: str = "all") -> list[dict]:
        """
        Get all issues for a specific repository.

        Args:
            repository_full_name: Repository in format "owner/repo-name"
            state: Issue state ("open", "closed", "all")

        Returns:
            List of issue dictionaries: list[dict]
        """
        issues = []
        page = 1
        per_page = 100

        logger.info(f"Fetching issues for {repository_full_name}...")

        while True:
            url = f"{self.base_url}/repos/{repository_full_name}/issues"
            params = {
                "state": state,
                "page": page,
                "per_page": per_page,
                "sort": "updated",
                "direction": "desc"
            }

            response = self._make_request(url, params)
            page_issues = response.json()

            if not page_issues:
                break

            actual_issues = [issue for issue in page_issues if "pull_request" not in issue]
            issues.extend(actual_issues)

            logger.info(
                f"Fetched page {page}: {len(actual_issues)} issues (filtered {len(page_issues) - len(actual_issues)} PRs)")
            page += 1

            time.sleep(0.1)

        logger.info(f"Total issues found for {repository_full_name}: {len(issues)}")
        return issues

    def validate_token(self) -> bool:
        """
        Validate if the Github token is valid.

        Returns:
            Whether the Github token is valid: boolean
        """

        url = f"{self.base_url}/user"

        try:
            response = self._make_request(url)
            user_info = response.json()
            logger.info(f"Token validated for user: {user_info.get('login', 'Unknown')}")
            return True
        except requests.exceptions.HTTPError as e:
            logger.error("Invalid Github token")
            return False
