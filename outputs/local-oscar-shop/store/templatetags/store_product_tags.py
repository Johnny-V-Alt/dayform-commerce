from django import template
from django.utils.html import strip_tags
import re
from oscar.core.loading import get_class

register = template.Library()


@register.simple_tag
def product_detail_content(product):
    """Read optional Oscar attributes, maintained by the existing dashboard."""
    description = product.description or (product.parent.description if product.is_child else "")
    content = {"description": description, "summary": "", "materials": "", "dimensions": "", "care": "", "image_note": "", "other": []}
    known = {"product_summary": "summary", "materials": "materials", "dimensions": "dimensions", "care_instructions": "care", "image_note": "image_note"}
    for item in product.get_attribute_values():
        if item.attribute.code in ("colour_hex", "color_hex"):
            continue
        value = item.value_as_text
        if value is None or value == "":
            continue
        value = str(value)
        if item.attribute.type == "richtext":
            value = strip_tags(value)
        if item.attribute.code in known:
            content[known[item.attribute.code]] = value
        else:
            content["other"].append({"name": item.attribute.name, "value": value})
    return content


@register.simple_tag
def store_purchase_info(request, product):
    if hasattr(product, "_browse_purchase"):
        return product._browse_purchase
    if not product.is_parent:
        return request.strategy.fetch_for_product(product)
    purchase = request.strategy.fetch_for_parent(product)
    offers = [request.strategy.fetch_for_product(child) for child in product.get_public_children()]
    priced = [offer for offer in offers if offer.price.exists]
    available = [offer for offer in priced if offer.availability.is_available_to_buy]
    candidates = available or priced
    if not candidates or len({offer.price.currency for offer in candidates}) != 1:
        return purchase._replace(price=get_class("partner.prices", "Unavailable")())
    lowest = min(candidates, key=lambda offer: offer.price.incl_tax if offer.price.is_tax_known else offer.price.excl_tax)
    return purchase._replace(price=lowest.price)


@register.simple_tag
def product_variant_options(request, product):
    family = product if product.is_parent else product.parent if product.is_child else None
    result = {"family": family, "items": [], "selected": product.is_child, "label": "Options"}
    if family is None:
        return result
    for child in family.children.filter(is_public=True).select_related("parent__product_class").prefetch_related("stockrecords", "attribute_values__attribute").order_by("id"):
        values = {item.attribute.code: item.value_as_text for item in child.get_attribute_values()}
        colour = values.get("colour") or values.get("color")
        axes = [str(values[code]) for code in ("colour", "color", "size", "finish") if values.get(code)]
        label = " / ".join(axes) or child.get_title()
        hex_value = str(values.get("colour_hex") or values.get("color_hex") or "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", hex_value):
            hex_value = ""
        purchase = request.strategy.fetch_for_product(child)
        result["items"].append({"product": child, "label": label, "hex": hex_value, "purchase": purchase, "selected": child.pk == product.pk, "buyable": purchase.price.exists and purchase.availability.is_available_to_buy, "has_colour": bool(colour)})
    if result["items"] and all(item["has_colour"] for item in result["items"]):
        result["label"] = "Colour"
    return result
