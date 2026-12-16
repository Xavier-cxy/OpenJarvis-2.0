#!/usr/bin/env python3
"""Expand Jarvis capability: prioritize tasks by urgency and estimated time."""

def prioritize_tasks(tasks):
    """Return tasks sorted by urgency (lower=higher) then estimated time (seconds)."""
    return sorted(tasks, key=lambda t: (t.get("urgency", 5), t.get("estimated_time", 0)))

if __name__ == "__main__":
    sample = [
        {"name": "Update knowledge base", "urgency": 2, "estimated_time": 3600},
        {"name": "Check email", "urgency": 5, "estimated_time": 300},
        {"name": "Backup files", "urgency": 1, "estimated_time": 7200},
        {"name": "Reply to user", "urgency": 1, "estimated_time": 60},
    ]
    for i, task in enumerate(prioritize_tasks(sample), 1):
        print(f"{i}. {task['name']} (urgency={task['urgency']}, time={task['estimated_time']}s)")