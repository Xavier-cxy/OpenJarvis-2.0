# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Run local capabilities from the project launcher."""
import sys
from openjarvis.jarvis_routing.advanced import handle

if __name__ == "__main__":
    print(handle("/" + " ".join(sys.argv[1:]), "terminal"))
