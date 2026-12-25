def can_checkout(has_ticket, is_member):
    allowed = has_ticket or is_member
    return allowed
