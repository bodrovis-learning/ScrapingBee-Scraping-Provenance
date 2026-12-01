import json
import sys

from storage import ArtifactStore

store = ArtifactStore()
event = store.get_json(sys.argv[1])

print(json.dumps(event, indent=2, ensure_ascii=False))