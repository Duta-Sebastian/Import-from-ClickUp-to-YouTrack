# GitHub to YouTrack Sync

A Python tool that imports GitHub issues into YouTrack and keeps them synchronized.

## Features

- Import all issues from a GitHub repository to YouTrack
- Automatic YouTrack project creation
- Issue synchronization (updates in GitHub reflect in YouTrack)
- Handles rate limiting and error recovery
- Tracks sync history to avoid duplicate imports

## Requirements

- UV
- GitHub personal access token
- YouTrack instance with API access token

## Installation

1. Clone the repository
2. Install dependencies:
   ```
   uv sync
   ```

## Configuration

You need the following tokens:

### GitHub Token
1. Go to GitHub Settings > Developer settings > Personal access tokens
2. Generate a token with `repo` scope
3. Token format: `ghp_xxxxxxxxxxxxxxxxxxxx`

### YouTrack Token
1. Go to your YouTrack instance > Profile > Authentication
2. Create a permanent token
3. Token format: `perm:xxxxxxxxxxxxxxxxxxxx`

## Usage

Run the interactive setup:

```
uv run main.py
```

The program will:
1. Ask for your GitHub and YouTrack tokens
2. Validate the tokens
3. Show your GitHub repositories
4. Let you select which repository to sync
5. Create or use existing YouTrack project
6. Import all issues from GitHub to YouTrack

## How it works

### Part 1 - Import
- Connects to GitHub API to fetch all issues from selected repository
- Converts GitHub issues to YouTrack format (title, description, status)
- Creates corresponding tasks in YouTrack via REST API
- Stores mapping between GitHub and YouTrack issues

### Part 2 - Synchronization
- Tracks last update timestamps for each issue
- Only syncs issues that have been modified since last sync
- Updates existing YouTrack tasks when GitHub issues change
- Preserves GitHub metadata in YouTrack descriptions

## File Structure

- `main.py` - Interactive setup and main program
- `github_api.py` - GitHub API client
- `youtrack_api.py` - YouTrack API client
- `sync_storage.py` - JSON-based storage for tracking synced issues

## Storage

The tool creates local JSON files to track:
- `config_[project].json` - Configuration settings
- `sync_[project].json` - Issue mappings and sync history

## Status Mapping

GitHub issue states are mapped to YouTrack as follows:
- `open` → `Open`
- `closed` → `Fixed`

## Rate Limiting

The tool handles API rate limits automatically:
- GitHub: Respects X-RateLimit headers
- YouTrack: Handles 429 responses with retry logic
- Includes exponential backoff for server errors

## Error Handling

- Validates tokens before starting
- Retries failed requests with backoff
- Continues import even if individual issues fail
- Logs all operations for troubleshooting