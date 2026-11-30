import unittest
from datetime import datetime
from pickle import (
	dumps,
	loads,
)

from BeatKeeper import (
	Month,
	Properties,
	Weekday,
)
from BeatKeeper.Cron import Cron


class CronTests(unittest.TestCase):
	def test_calendar_constants_and_ranges(self) -> None:
		cron: Cron = Cron(Properties(
			minute="0",
			hour="0",
			month=Month(Month.JANUARY, Month.MARCH),
			weekday=Weekday(Weekday.MONDAY, Weekday.FRIDAY),
		))
		self.assertTrue(cron.matches(datetime(2024, 1, 1)))
		self.assertTrue(cron.matches(datetime(2024, 3, 29)))
		self.assertFalse(cron.matches(datetime(2024, 1, 6)))
		self.assertFalse(cron.matches(datetime(2024, 4, 1)))
		sunday: Cron = Cron(Properties(
			month=Month(1),
			weekday=Weekday(0),
		))
		self.assertTrue(sunday.matches(datetime(2024, 1, 7)))
		self.assertFalse(sunday.matches(datetime(2024, 1, 8)))
		monday: Cron = Cron(Properties(
			month=Month.JANUARY,
			weekday=Weekday.MONDAY,
		))
		self.assertTrue(monday.matches(datetime(2024, 1, 8)))
		self.assertFalse(monday.matches(datetime(2024, 1, 7)))
		numeric_range: Cron = Cron(Properties(
			month=Month(1, 3),
			weekday=Weekday(1, 5),
		))
		self.assertTrue(numeric_range.matches(datetime(2024, 3, 29)))
		self.assertFalse(numeric_range.matches(datetime(2024, 4, 1)))
		for pattern in (
			Weekday(Weekday.MONDAY, Weekday.FRIDAY),
			Month(1, 3),
		):
			with self.subTest(pattern=pattern):
				self.assertEqual(loads(dumps(pattern)), pattern)
				self.assertIs(type(loads(dumps(pattern))), type(pattern))
		with self.assertRaises(TypeError):
			Weekday(True)
		with self.assertRaises(TypeError):
			Month(1, 2.5)
		with self.assertRaises(ValueError):
			Cron(Properties(weekday=Weekday(Weekday.FRIDAY, Weekday.MONDAY)))
		return

	def test_day_field_type_errors_use_public_names(self) -> None:
		with self.assertRaisesRegex(TypeError, "day 패턴"):
			Properties(day=1)
		with self.assertRaisesRegex(TypeError, "weekday 패턴"):
			Properties(weekday=1)
		return

	def test_fields_and_names(self) -> None:
		cron: Cron = Cron(Properties(
			minute="*/15",
			hour="8-10/2",
			day="1,15",
			month="jan,MaR",
			weekday="mon-fri",
		))
		self.assertTrue(cron.matches(datetime(2024, 1, 15, 8, 30)))
		self.assertTrue(cron.matches(datetime(2024, 3, 4, 10, 45)))
		self.assertFalse(cron.matches(datetime(2024, 3, 4, 9, 45)))
		self.assertFalse(cron.matches(datetime(2024, 2, 4, 8, 0)))
		return

	def test_day_rules(self) -> None:
		limited: Cron = Cron(Properties(
			minute="0",
			hour="0",
			day="13",
			weekday="mon",
		))
		self.assertTrue(limited.matches(datetime(2024, 5, 13)))
		self.assertTrue(limited.matches(datetime(2024, 5, 20)))
		self.assertTrue(limited.matches(datetime(2024, 6, 13)))
		self.assertFalse(limited.matches(datetime(2024, 6, 14)))
		wildcard: Cron = Cron(Properties(
			minute="0",
			hour="0",
			day="*/2",
			weekday="mon",
		))
		self.assertTrue(wildcard.matches(datetime(2024, 5, 13)))
		self.assertFalse(wildcard.matches(datetime(2024, 5, 20)))
		self.assertFalse(wildcard.matches(datetime(2024, 5, 15)))
		for sunday in (
			"0",
			"7",
			"sun",
		):
			cron: Cron = Cron(Properties(
				minute="0",
				hour="0",
				weekday=sunday,
			))
			self.assertTrue(cron.matches(datetime(2024, 5, 19)))
		return

	def test_invalid_field_patterns(self) -> None:
		invalid: tuple[Properties, ...] = (
			Properties(minute="@daily"),
			Properties(minute="60"),
			Properties(hour="24"),
			Properties(day="0"),
			Properties(month="13"),
			Properties(weekday="8"),
			Properties(minute="1/2"),
			Properties(minute="*/0"),
			Properties(minute="3-1"),
			Properties(minute="1,,2"),
			Properties(month="xyz"),
			Properties(weekday="mon#2"),
		)
		for properties in invalid:
			with self.subTest(properties=properties):
				with self.assertRaises(ValueError):
					Cron(properties)
		return
