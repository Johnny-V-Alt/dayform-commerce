from django.test import SimpleTestCase
from .aftercare_grounding import answer_issues


class GroundingTests(SimpleTestCase):
    def test_disclaimers_are_allowed_but_invented_workflows_are_not(self):
        self.assertEqual(answer_issues('No photo upload; we will not automatically refund you.', 'Explain policy', {}), [])
        self.assertEqual(answer_issues('不支持上传照片，也不会自动退款。', '请解释', {}), [])
        self.assertIn('unsupported_workflow', answer_issues('Please upload photos.', 'Explain policy', {}))

    def test_language_date_and_identifier_boundaries(self):
        facts = {'order_facts':{'order_summary':{'number':'ORDER-001'},
            'shipment_status':{'parcels':[{'tracking_number':'TRACK-002'}]}}}
        self.assertIn('response_language_mismatch', answer_issues('您好', 'Where is it?', facts))
        self.assertIn('tracking_is_not_order_number', answer_issues('Order number is TRACK-002', 'Where?', facts))
        self.assertIn('unsupported_date', answer_issues('Arrives 2030-01-01', 'When?', facts))
        self.assertEqual(answer_issues('Order number is ORDER-001; tracking number is TRACK-002.', 'Where?', facts), [])
