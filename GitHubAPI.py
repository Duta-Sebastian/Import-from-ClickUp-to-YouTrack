import json
import logging
import sys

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

    def get_all_repositories(self):
        """Get all repositories for a specific token."""
        url = self.base_url + "/user/repos"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        repos = response.json()
        return [repo['full_name'] for repo in repos]

    def get_issues_for_repository(self, repository_full_name: str):
        """Get all issues for a specific repository for a specific token."""
        url = self.base_url + "/repos/" + repository_full_name + "/issues"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        response.json()
        json.dump(response.json(), sys.stdout)
