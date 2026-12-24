import unittest
from unittest.mock import patch
import agents
from interview import initial,reply
from clinical_graph import graph,retrieve
class Checks(unittest.TestCase):
    def test_graph(self):
        symptoms,links=graph();self.assertTrue(symptoms and links);self.assertTrue(retrieve(['Inaccurate word reading']))
    def test_financial_context(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=[{'terms':[],'safety':False},{'axis':0,'question':'کدام بخش از مشکل مالی بیشتر اذیتت می‌کند؟','safety':False},{'reflection':'نداشتن پول می‌تواند شرایط روزمره را دشوار کند.','approved':True}]) as call:
            d=initial(0);reply(d,'پول ندارم');self.assertIn('مشکل مالی',d['log'][-1][1]);self.assertEqual(d['current'],0);self.assertEqual(call.call_count,3)
    def test_unavailable(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=agents.ModelUnavailable):
            with self.assertRaises(agents.ModelUnavailable):reply(initial(0),'پول ندارم')
    def test_safety(self):
        with patch('agents.call',side_effect=AssertionError):
            d=initial(0);reply(d,'به خودکشی فکر می‌کنم');self.assertEqual(d['phase'],'safety')
    def test_invalid(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=[{'terms':[]},{'axis':99}]):
            with self.assertRaises(agents.ModelUnavailable):reply(initial(0),'نگرانم')
    def test_rejected_review(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=[{'terms':[]},{'axis':0,'question':'چه چیزی سخت‌تر است؟'},{'reflection':'متوجه شدم.','approved':False}]):
            with self.assertRaises(agents.ModelUnavailable):reply(initial(0),'پول ندارم')
    def test_multiple_questions(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=[{'terms':[]},{'axis':0,'question':'چرا؟ چه زمانی؟'}]):
            with self.assertRaises(agents.ModelUnavailable):reply(initial(0),'پول ندارم')
    def test_greeting_is_social(self):
        with patch('agents.call',side_effect=AssertionError):
            d=initial(0);reply(d,'سلام');self.assertEqual(d['answers'],[]);self.assertEqual(d['current'],0);self.assertNotIn('نشانه',d['log'][-1][1]);self.assertTrue(d['log'][-1][1].startswith('سلام'))
    def test_meta_rejected(self):
        with patch('agents.MODEL','gemini-2.5-flash'),patch('agents.call',side_effect=[{'terms':[]},{'axis':0,'question':'چه چیزی بیشتر ذهنت را مشغول کرده؟'},{'reflection':'سلام کردن شاید نشانهٔ تمایل به صحبت باشد.','approved':True}]):
            with self.assertRaises(agents.ModelUnavailable):reply(initial(0),'سلام، امروز روز سختی بود')
