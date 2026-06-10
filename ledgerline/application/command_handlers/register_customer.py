from __future__ import annotations

import uuid

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.aggregates import Customer
from ledgerline.domain.commands.customer_commands import RegisterCustomer


class RegisterCustomerHandler:
    """Registers a customer. Email uniqueness is enforced at the edge (the
    customers blueprint checks the projection) plus a DB unique constraint as the
    race backstop — an aggregate can't see global state, so it can't own this rule.
    """

    def __call__(self, command: RegisterCustomer, uow: IUnitOfWork) -> uuid.UUID:
        customer_id = uuid.uuid4()
        customer = Customer(customer_id)
        customer.register(email=command.email, full_name=command.full_name)
        uow.customers.save(customer)
        return customer_id
