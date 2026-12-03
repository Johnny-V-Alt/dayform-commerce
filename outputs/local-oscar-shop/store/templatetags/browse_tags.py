from django import template
from store.browse import query_url

register = template.Library()


@register.simple_tag(takes_context=True)
def browse_query(context, **changes):
    return query_url(context["request"], **changes)
