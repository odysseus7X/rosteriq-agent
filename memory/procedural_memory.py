import yaml
import os
import shutil
from datetime import datetime

PROCEDURES_DIR = os.path.join(os.path.dirname(__file__), "..", "procedures")
VERSIONS_DIR = os.path.join(PROCEDURES_DIR, "versions")


class ProceduralMemory:

    def __init__(self, procedures_path="procedures"):
        self.procedures = {}
        self.load_procedures(procedures_path)

    def load_procedures(self, path):
        for file in os.listdir(path):
            if file.endswith(".yaml"):
                with open(os.path.join(path, file)) as f:
                    procedure = yaml.safe_load(f)

                self.procedures[procedure["name"]] = procedure

    def get_procedure(self, name):
        return self.procedures.get(name)

    def list_procedures(self):
        return list(self.procedures.keys())

    def save_procedure(self, name: str, updated: dict):
        """Save updated procedure to YAML, versioning the old one first."""
        os.makedirs(VERSIONS_DIR, exist_ok=True)
        path = os.path.join(PROCEDURES_DIR, f"{name}.yaml")

        # Archive current version before overwriting
        if os.path.exists(path):
            timestamp = datetime.now().strftime("%Y-%m-%dT%H-%M")
            archive_path = os.path.join(VERSIONS_DIR, f"{name}_{timestamp}.yaml")
            shutil.copy2(path, archive_path)

        with open(path, "w") as f:
            yaml.dump(updated, f, default_flow_style=False)

    def get_procedure_history(self, name: str) -> list:
        """Return list of archived versions for a procedure, newest first."""
        if not os.path.exists(VERSIONS_DIR):
            return []
        files = [
            f
            for f in os.listdir(VERSIONS_DIR)
            if f.startswith(name) and f.endswith(".yaml")
        ]
        return sorted(files, reverse=True)
