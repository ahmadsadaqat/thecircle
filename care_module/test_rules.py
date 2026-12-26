"""Run with the bench Python, without opening a database."""
import unittest
from datetime import date
import frappe
from care_module.availability import availability, overlaps, clock, minute
from care_module.reporting import performance


class Rules(unittest.TestCase):
    def test_intervals(self):
        self.assertTrue(overlaps(540,585,584,610))
        self.assertFalse(overlaps(540,585,585,610))
        for value in (0,60,720,1439):
            self.assertEqual(minute(clock(value)),value)

    def test_hours_break_leave_and_capacity(self):
        info=dict(windows=[[540,1020]],pause=[780,840],limit=3)
        self.assertEqual(availability(info,540,585,0),"")
        self.assertEqual(availability(info,530,580,0),"Outside working hours")
        self.assertEqual(availability(info,779,805,1),"Break")
        self.assertEqual(availability(info,840,880,3),"Daily limit")
        self.assertEqual(availability({"block":"Leave"},540,585,0),"Leave")

    def test_workload(self):
        rows=[frappe._dict(session_date="2026-12-24",status=status,session_type=kind,is_substitute=sub)
              for status,kind,sub in [("Completed","Regular",0),("Completed","Regular",1),
              ("Completed","Makeup",1),("Child Absent","Regular",0),("Scheduled","Regular",0),
              ("Cancelled","Regular",0),("Rescheduled","Regular",0)]]
        days=[date(2026,12,24),date(2026,12,25)]
        data=performance(rows,days,{"2026-12-25":1})
        self.assertEqual(data[0][2:],[5,1,1,1,1,3,0,"60.00%"])
        self.assertEqual(data[1][-2:],[1,"N/A"])
        self.assertEqual(performance(rows,days,{},True)[0][2:],data[0][2:])
