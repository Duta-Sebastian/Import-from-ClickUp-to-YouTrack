#!/usr/bin/env python3
"""
Interactive GitHub to YouTrack Sync Tool

A user-friendly tool that:
1. Gets your GitHub repositories
2. Let's you choose which one to sync
3. Auto-creates YouTrack project if needed
4. Imports all issues
5. Starts webhook server

Usage:
    python interactive_sync.py
"""

import json
import logging

import time

from github_api import GitHubAPI
from youtrack_api import YouTrackAPI
from sync_storage import SyncStorage

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class InteractiveSyncTool:
    """Interactive tool for setting up GitHub to YouTrack sync."""

    def __init__(self):
        self.github = None
        self.youtrack = None
        self.storage = None
        self.config = {}
        self.selected_repo = None
        self.project_id = None

    def run(self):
        """Main interactive flow."""
        print("🚀 GitHub to YouTrack Sync Tool")
        print("=" * 40)
        print()

        try:
            # Step 1: Get tokens and initialize APIs
            self._setup_apis()

            # Step 2: Select repository
            self._select_repository()

            # Step 3: Setup YouTrack project
            self._setup_youtrack_project()

            # Step 4: Import issues
            self._import_issues()

            # Step 6: Save configuration and start
            self._finalize_setup()

        except KeyboardInterrupt:
            print("\n\n❌ Setup cancelled by user")
        except Exception as e:
            logger.error(f"Setup failed: {e}")
            print(f"\n❌ Error: {e}")

    def _setup_apis(self):
        """Setup GitHub and YouTrack APIs."""
        print("🔑 API Setup")
        print("-" * 20)

        # GitHub token
        github_token = input("Enter your GitHub token (ghp_...): ").strip()
        if not github_token:
            raise ValueError("GitHub token is required")

        print("🔍 Validating GitHub token...")
        self.github = GitHubAPI(github_token)

        if not self.github.validate_token():
            raise ValueError("Invalid GitHub token")

        print("✅ GitHub token valid")

        # YouTrack setup
        youtrack_url = input("Enter your YouTrack URL (https://company.myjetbrains.com/youtrack): ").strip()
        if not youtrack_url:
            raise ValueError("YouTrack URL is required")

        youtrack_token = input("Enter your YouTrack token (perm:...): ").strip()
        if not youtrack_token:
            raise ValueError("YouTrack token is required")

        print("🔍 Validating YouTrack token...")
        # Create temporary YouTrack API with dummy project
        temp_youtrack = YouTrackAPI(youtrack_url, youtrack_token, "TEMP")

        if not temp_youtrack.validate_token():
            raise ValueError("Invalid YouTrack token")

        print("✅ YouTrack token valid")

        # Store config
        self.config = {
            "github_token": github_token,
            "youtrack_url": youtrack_url,
            "youtrack_token": youtrack_token
        }

        print()

    def _select_repository(self):
        """Let user select repository from their GitHub repos."""
        print("📁 Repository Selection")
        print("-" * 20)

        print("🔍 Fetching your GitHub repositories...")
        repos = self.github.get_all_repositories()

        if not repos:
            raise ValueError("No repositories found")

        print(f"\n✅ Found {len(repos)} repositories")
        print("\nSelect a repository to sync:")
        print()

        # Show first 20 repos (most common case)
        display_repos = repos[:20]

        for i, repo in enumerate(display_repos, 1):
            print(f"{i:2d}. {repo}")

        if len(repos) > 20:
            print(f"    ... and {len(repos) - 20} more")
            print("\nShowing first 20 repositories only.")

        print()

        while True:
            try:
                choice = input(f"Enter repository number (1-{len(display_repos)}): ").strip()

                if not choice:
                    continue

                repo_index = int(choice) - 1

                if 0 <= repo_index < len(display_repos):
                    self.selected_repo = display_repos[repo_index]
                    break
                else:
                    print(f"Please enter a number between 1 and {len(display_repos)}")

            except ValueError:
                print("Please enter a valid number")

        print(f"\n✅ Selected repository: {self.selected_repo}")
        print()

    def _setup_youtrack_project(self):
        """Setup or create YouTrack project."""
        print("🎯 YouTrack Project Setup")
        print("-" * 20)

        # Generate project ID from repo name
        repo_name = self.selected_repo.split("/")[1]
        suggested_project_id = repo_name.upper().replace("-", "").replace("_", "")[:10]

        print(f"Repository: {self.selected_repo}")
        print(f"Suggested project ID: {suggested_project_id}")
        print()

        project_id = input(f"Enter YouTrack project ID [{suggested_project_id}]: ").strip()
        if not project_id:
            project_id = suggested_project_id

        # Initialize YouTrack API with project key
        self.youtrack = YouTrackAPI(
            self.config["youtrack_url"],
            self.config["youtrack_token"],
            project_id
        )

        # Check if project exists
        print(f"🔍 Checking if project '{project_id}' exists...")

        try:
            existing_project = self.youtrack.get_project_by_id(project_id)

            if existing_project:
                print(f"✅ Project '{project_id}' already exists: {existing_project.get('name', 'Unknown')}")
            else:
                # Create new project
                print(f"📋 Project '{project_id}' doesn't exist. Creating it...")

                project_name = f"GitHub Sync: {repo_name}"
                description = f"Auto-created for syncing GitHub repository: {self.selected_repo}"

                print(f"Project name: {project_name}")
                print(f"Description: {description}")
                print()

                confirm = input("Create this project? [Y/n]: ").strip().lower()
                if confirm in ['', 'y', 'yes']:
                    created_project = self.youtrack.create_project(
                        short_name=project_id,
                        name=project_name,
                        description=description
                    )
                    print(f"✅ Created project: {created_project.get('key', project_id)}")
                else:
                    raise ValueError("Project creation cancelled")

            self.project_id = project_id

        except Exception as e:
            print(f"❌ Error with project setup: {e}")
            raise

        print()

    def _import_issues(self):
        """Import issues from GitHub to YouTrack."""
        print("📥 Issue Import")
        print("-" * 20)

        # Get issue count first
        print(f"🔍 Checking issues in {self.selected_repo}...")
        issues = self.github.get_issues_for_repository(self.selected_repo)

        if not issues:
            print("ℹ️  No issues found in this repository")
            return

        print(f"📊 Found {len(issues)} issues")

        # Show sample issues
        print("\nSample issues:")
        for i, issue in enumerate(issues[:3], 1):
            status_icon = "🟢" if issue["state"] == "open" else "🔴"
            print(f"  {i}. {status_icon} #{issue['number']}: {issue['title'][:50]}...")

        if len(issues) > 3:
            print(f"  ... and {len(issues) - 3} more issues")

        print()

        confirm = input(f"Import all {len(issues)} issues to YouTrack? [Y/n]: ").strip().lower()
        if confirm not in ['', 'y', 'yes']:
            print("⏭️  Skipping import")
            return

        storage_file = f"sync_{self.project_id.lower()}.json"
        self.storage = SyncStorage(storage_file)

        # Import issues
        print(f"\n🚀 Importing {len(issues)} issues...")

        stats = {"imported": 0, "updated": 0, "skipped": 0, "errors": 0}

        for i, issue in enumerate(issues, 1):
            try:
                github_id = issue["id"]
                github_number = issue["number"]

                # Check if needs update/import
                if not self.storage.needs_update(github_id, issue["updated_at"]):
                    print(f"  ⏭️  #{github_number} up to date")
                    stats["skipped"] += 1
                    continue

                # Check if issue exists (for update) or needs creation
                existing_youtrack_id = self.storage.get_youtrack_id(github_id)

                if existing_youtrack_id:
                    # Update existing issue
                    print(f"  🔄 Updating #{github_number}: {issue['title'][:40]}...")
                    youtrack_issue = self.youtrack.update_issue_from_github(existing_youtrack_id, issue)
                    stats["updated"] += 1
                    action = "Updated"
                else:
                    # Create new issue
                    print(f"  📝 Importing #{github_number}: {issue['title'][:40]}...")
                    youtrack_issue = self.youtrack.create_issue_from_github(issue)
                    stats["imported"] += 1
                    action = "Created"

                # Save/update mapping
                self.storage.save_mapping(
                    github_id,
                    github_number,
                    youtrack_issue.get("id", existing_youtrack_id),
                    issue["updated_at"],
                    self.selected_repo
                )

                youtrack_id = youtrack_issue.get("idReadable", youtrack_issue.get("id", existing_youtrack_id))
                print(f"  ✅ {action} {youtrack_id}")

                # Progress indicator
                if i % 5 == 0:
                    print(f"     Progress: {i}/{len(issues)} ({i / len(issues) * 100:.0f}%)")

                # Rate limiting
                time.sleep(0.5)

            except Exception as e:
                logger.error(f"Error processing issue #{issue['number']}: {e}")
                stats["errors"] += 1

        print(f"\n✅ Import completed!")
        print(f"   📈 Imported: {stats['imported']}")
        print(f"   🔄 Updated: {stats['updated']}")
        print(f"   ⏭️  Skipped: {stats['skipped']}")
        print(f"   ❌ Errors: {stats['errors']}")
        print()

    def _finalize_setup(self):
        """Save configuration and offer to start webhook."""
        print("💾 Finalizing Setup")
        print("-" * 20)

        # Complete configuration
        self.config.update({
            "youtrack_project_id": self.project_id,
            "selected_repo": self.selected_repo,
            "storage_file": f"sync_{self.project_id.lower()}.json"
        })

        # Save config
        config_file = f"config_{self.project_id.lower()}.json"
        with open(config_file, 'w') as f:
            json.dump(self.config, f, indent=2)

        print(f"✅ Configuration saved: {config_file}")

        if not self.config.get("setup_webhook"):
            print("\n🎉 Setup complete!")
            print(f"   📁 Repository: {self.selected_repo}")
            print(f"   🎯 YouTrack Project: {self.project_id}")
            print(f"   📊 Issues imported: {self.storage.get_stats()['total_mappings'] if self.storage else 0}")
            return

        print(f"\n🎉 Setup complete! Ready to start webhook server.")
        print(f"   📁 Repository: {self.selected_repo}")
        print(f"   🎯 YouTrack Project: {self.project_id}")
        print(f"   📊 Issues imported: {self.storage.get_stats()['total_mappings'] if self.storage else 0}")
        print()


def main():
    """Main entry point."""
    print()

    # Run interactive setup
    tool = InteractiveSyncTool()
    tool.run()


if __name__ == "__main__":
    main()