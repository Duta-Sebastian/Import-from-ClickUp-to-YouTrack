import logging
import time
from typing import Optional, Dict

import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class YouTrackAPI:
    def __init__(self, base_url: str, token: str, project_id: str):
        self.base_url = base_url.rstrip('/')
        self.token = token
        self.project_id = project_id
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

    def _make_request(self, method: str, url: str, params: Optional[Dict] = None,
                      json_data: Optional[Dict] = None, max_retries: int = 5) -> requests.Response:
        for attempt in range(max_retries):
            try:
                if method.upper() == "GET":
                    response = requests.get(url, headers=self.headers, params=params, timeout=30)
                elif method.upper() == "POST":
                    response = requests.post(url, headers=self.headers, json=json_data, timeout=30)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")

                if 200 <= response.status_code < 300:
                    return response

                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', 60))
                    logger.warning(
                        f"Rate limit exceeded. Waiting {retry_after} seconds... (attempt {attempt + 1}/{max_retries})")
                    time.sleep(retry_after)
                    continue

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

    def validate_token(self) -> bool:
        url = f"{self.base_url}/api/users/me"

        try:
            response = self._make_request("GET", url)
            user_info = response.json()
            logger.info(
                f"YouTrack token validated for user: {user_info.get('login', user_info.get('name', 'Unknown'))}")
            return True

        except requests.exceptions.HTTPError:
            logger.error("Invalid YouTrack token")
            return False

    def get_project_by_id(self, project_id: str) -> Optional[Dict]:
        url = f"{self.base_url}/api/admin/projects/{project_id}"
        params = {
            "fields": "id,name,shortName,key,description,archived,leader(id,login,name)"
        }

        try:
            response = self._make_request("GET", url, params=params)
            return response.json()

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                return None
            raise

    def create_project(self, short_name: str, name: str, description: str = "", leader_id: str = None) -> Dict:
        url = f"{self.base_url}/api/admin/projects"

        if not leader_id:
            user_info = self._make_request("GET", f"{self.base_url}/api/users/me").json()
            leader_id = user_info.get("id")

        project_data = {
            "shortName": short_name,
            "name": name,
            "description": description,
            "leader": {"id": leader_id}
        }

        params = {
            "fields": "id,shortName,name,leader(id,login,name)"
        }

        logger.info(f"Creating YouTrack project: {short_name} - {name}")
        response = self._make_request("POST", url, params=params, json_data=project_data)
        created_project = response.json()

        logger.info(f"Created YouTrack project: {created_project.get('shortName', 'unknown')}")
        return created_project

    def create_issue_from_github(self, github_issue: Dict) -> Dict:
        url = f"{self.base_url}/api/issues"

        youtrack_task = self._convert_to_youtrack_structure(github_issue)

        issue_data = {
            "project": {"shortName": self.project_id},
            "summary": youtrack_task["title"],
            "description": youtrack_task["description"],
            "customFields": [
                {
                    "name": "State",
                    "$type": "StateIssueCustomField",
                    "value": {"name": youtrack_task["status"]}
                }
            ]
        }

        logger.info(f"Creating YouTrack issue for GitHub #{github_issue['number']}: {youtrack_task['title']}")

        response = self._make_request("POST", url, json_data=issue_data)
        created_issue = response.json()
        logger.info(f"Created YouTrack issue: {created_issue.get('idReadable', 'unknown')}")
        return created_issue

    def _convert_to_youtrack_structure(self, github_issue: Dict) -> Dict:
        status_mapping = {
            "open": "Open",
            "closed": "Fixed"
        }

        title = github_issue.get("title") or ""
        if isinstance(title, str):
            title = title.strip()
        else:
            title = str(title) if title is not None else ""

        if not title:
            title = f"GitHub Issue #{github_issue['number']}"
        if len(title) > 255:
            title = title[:252] + "..."

        youtrack_task = {
            "id": str(github_issue["id"]),
            "title": title,
            "status": status_mapping.get(github_issue["state"], "Open"),
            "description": self._format_description_with_metadata(github_issue)
        }

        return youtrack_task

    def _format_description_with_metadata(self, github_issue: Dict) -> str:
        description_parts = []

        github_body = github_issue.get("body") or ""
        if isinstance(github_body, str):
            github_body = github_body.strip()
        else:
            github_body = str(github_body) if github_body is not None else ""

        if github_body:
            if len(github_body) > 32000:
                github_body = github_body[:32000] + "\n\n[Content truncated...]"
            description_parts.append(github_body)
            description_parts.append("")

        description_parts.append("---")
        description_parts.append("**GitHub Information:**")
        description_parts.append(f"- GitHub ID: {github_issue['id']}")
        description_parts.append(f"- Issue Number: #{github_issue['number']}")

        user = github_issue.get("user", {})
        if user:
            description_parts.append(f"- Author: @{user.get('login', 'unknown')}")

        description_parts.append(f"- Created: {github_issue.get('created_at', 'unknown')}")
        description_parts.append(f"- Updated: {github_issue.get('updated_at', 'unknown')}")
        description_parts.append(f"- URL: {github_issue.get('html_url', 'unknown')}")
        description_parts.append(f"- Status: {github_issue.get('state', 'unknown')}")

        labels = github_issue.get("labels", [])
        if labels and isinstance(labels, list):
            label_names = []
            for label in labels:
                if isinstance(label, dict) and "name" in label:
                    label_names.append(label["name"])
            if label_names:
                description_parts.append(f"- Labels: {', '.join(label_names)}")

        assignee = github_issue.get("assignee")
        if assignee and isinstance(assignee, dict):
            assignee_login = assignee.get("login")
            if assignee_login:
                description_parts.append(f"- Assignee: @{assignee_login}")

        final_description = "\n".join(description_parts)

        if len(final_description) > 32000:
            final_description = final_description[:32000] + "\n\n[Content truncated...]"

        return final_description

    def update_issue_from_github(self, youtrack_id: str, github_issue: Dict) -> Dict:
        url = f"{self.base_url}/api/issues/{youtrack_id}"

        youtrack_task = self._convert_to_youtrack_structure(github_issue)

        update_data = {
            "summary": youtrack_task["title"],
            "description": youtrack_task["description"],
            "customFields": [
                {
                    "name": "State",
                    "$type": "StateIssueCustomField",
                    "value": {"name": youtrack_task["status"]}
                }
            ]
        }

        logger.info(f"Updating YouTrack issue {youtrack_id} from GitHub #{github_issue['number']}")
        response = self._make_request("POST", url, json_data=update_data)

        logger.info(f"Updated YouTrack issue: {youtrack_id}")
        return response.json()

    def get_issue(self, issue_id: str) -> Optional[Dict]:
        url = f"{self.base_url}/api/issues/{issue_id}"
        params = {
            "fields": "id,idReadable,summary,description,created,updated,customFields(name,value(name))"
        }

        try:
            response = self._make_request("GET", url, params=params)
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                return None
            raise