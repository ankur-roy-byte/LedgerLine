"""KYC command handlers — load the Customer, apply a transition, save."""
from __future__ import annotations

from ledgerline.application.unit_of_work import IUnitOfWork
from ledgerline.domain.commands.customer_commands import (
    RejectKyc,
    RequestKycResubmission,
    SubmitKycDocuments,
    VerifyKyc,
)


class SubmitKycDocumentsHandler:
    def __call__(self, command: SubmitKycDocuments, uow: IUnitOfWork) -> None:
        customer = uow.customers.load(command.customer_id)
        customer.submit_kyc_documents(command.document_refs)
        uow.customers.save(customer)


class VerifyKycHandler:
    def __call__(self, command: VerifyKyc, uow: IUnitOfWork) -> None:
        customer = uow.customers.load(command.customer_id)
        customer.verify_kyc(command.verified_by)
        uow.customers.save(customer)


class RejectKycHandler:
    def __call__(self, command: RejectKyc, uow: IUnitOfWork) -> None:
        customer = uow.customers.load(command.customer_id)
        customer.reject_kyc(command.reason)
        uow.customers.save(customer)


class RequestKycResubmissionHandler:
    def __call__(self, command: RequestKycResubmission, uow: IUnitOfWork) -> None:
        customer = uow.customers.load(command.customer_id)
        customer.request_kyc_resubmission(command.reason)
        uow.customers.save(customer)
