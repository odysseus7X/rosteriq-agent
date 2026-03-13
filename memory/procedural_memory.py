import yaml
import os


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