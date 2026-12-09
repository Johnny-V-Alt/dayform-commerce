"""Conservative output checks, not a semantic accuracy judge."""
import json
import re


def answer_issues(answer, request, handoffs):
    issues = []
    for match in re.finditer(r'upload.{0,20}(photo|image)|上传.{0,12}(照片|图片)|automatically refund|自动退款', answer, re.I):
        prefix = answer[max(0, match.start()-30):match.start()]
        if not re.search(r'\b(no|not|cannot|never)\b|不会|没有|不支持|不能|无需', prefix, re.I):
            issues.append('unsupported_workflow')
    if not re.search(r'[\u4e00-\u9fff]', request) and re.search(r'[\u4e00-\u9fff]', answer):
        issues.append('response_language_mismatch')
    facts = json.dumps(handoffs, ensure_ascii=False)
    for date in re.findall(r'\b\d{4}-\d{2}-\d{2}\b', answer):
        if date not in facts:
            issues.append('unsupported_date')
    order = handoffs.get('order_facts', {}).get('order_summary', {})
    for parcel in handoffs.get('order_facts', {}).get('shipment_status', {}).get('parcels', []):
        tracking = parcel.get('tracking_number', '')
        if tracking and tracking != order.get('number') and re.search(
                r'(order\s*(number|id)|订单号|订单编号)\s*(is|为|是|:|：)?\s*'+re.escape(tracking), answer, re.I):
            issues.append('tracking_is_not_order_number')
    return sorted(set(issues))
