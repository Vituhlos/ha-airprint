"""Synthetic printer states shared by diagnostics regression tests."""
from dataclasses import dataclass

OID = "1.3.6.1.2.1.43.11.1.1"


@dataclass
class VirtualPrinter:
    online: bool = True
    black: int | None = 60
    color: int | None = 100
    paper_jam: bool = False
    out_of_paper: bool = False
    jobs: int = 0

    def submit(self):
        self.jobs += 1

    def finish(self):
        if self.online and not self.paper_jam and not self.out_of_paper and self.jobs:
            self.jobs -= 1
            return True
        return False

    def cancel(self):
        if self.jobs:
            self.jobs -= 1

    def canon_response(self):
        if not self.online:
            raise TimeoutError("Virtual printer offline")
        def tank(index, code, value):
            level = 11 if value is None else (100 - value) // 10
            mark = 3 if value is None else 2 if value == 0 else 0
            return f"inktank[{index}]=[{code},{level},{mark}];"
        return "var inktank=[]; " + tank(0,6,self.color) + tank(1,7,self.black)

    def snmp_response(self):
        if not self.online:
            raise TimeoutError("Virtual printer offline")
        rows = []
        for index, name, value in ((1,"Black ink",self.black),(2,"Color ink",self.color)):
            for column, item in ((5,6),(6,f'"{name}"'),(8,100),(9,-2 if value is None else value)):
                rows.append(f".{OID}.{column}.1.{index} {item}")
        return "\n".join(rows)

    def status(self):
        reasons = []
        if self.paper_jam:
            reasons.append("Paper jam")
        if self.out_of_paper:
            reasons.append("Out of paper")
        return {"driver":"virtual.ppd","online":self.online,
                "problem":bool(reasons) and self.online,
                "jobs":self.jobs,"reasons":reasons if self.online else []}
