"""Private local development verification review; never creates or activates accounts.

Sushant is the selected development reviewer. The independently checked WSL
principal and a private policy must pin one exact request, immutable applicant
snapshot, decision, evidence and database. This is not a hosted administrator role.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.dev_auth import selected_database_url
from app.identity_admin import verify_execution_principal
from app.schemas.restaurant_verification import VerificationReviewRequest
from app.services.restaurant_verification import review_verification_request

KIND = "restropilot-development-restaurant-verification-review"
REVIEWER = "local-development:uid:1000:user:sushant10"
MAX_POLICY_BYTES = 16 * 1024


class ReviewEnrollmentError(ValueError):
    pass


class ReviewEnrollment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")

    version: StrictInt
    kind: StrictStr
    linux_user: StrictStr
    uid: StrictInt
    issuer: StrictStr
    subject: StrictStr
    submission_fingerprint: StrictStr
    database_host: StrictStr
    database_port: StrictInt
    database_name: StrictStr
    request: VerificationReviewRequest


def _reject():
    raise ReviewEnrollmentError("Development verification review validation failed.") from None


def _policy(value):
    try:
        policy = ReviewEnrollment.model_validate(value)
        if (policy.version != 1 or policy.kind != KIND or policy.linux_user != "sushant10"
                or policy.uid != 1000 or policy.database_host != "127.0.0.1"
                or not 1 <= policy.database_port <= 65535):
            _reject()
        for text, bound in ((policy.issuer,512), (policy.subject,128), (policy.database_name,63)):
            if not text.strip() or len(text)>bound or "\x00" in text or any(c.isspace() for c in text):
                _reject()
        if (len(policy.submission_fingerprint)!=64
                or any(c not in "0123456789abcdef" for c in policy.submission_fingerprint)):
            _reject()
        return policy
    except Exception:
        _reject()


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result: _reject()
        result[key]=value
    return result


def load_review_enrollment(filename):
    path=Path(filename)
    if not path.is_absolute(): _reject()
    directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        parent=os.fstat(directory)
        if parent.st_uid!=1000 or stat.S_IMODE(parent.st_mode)!=0o700: _reject()
        fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        try:
            info=os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=1000
                    or stat.S_IMODE(info.st_mode)!=0o600 or info.st_size>MAX_POLICY_BYTES): _reject()
            with os.fdopen(fd,'rb',closefd=False) as source:
                body=source.read(MAX_POLICY_BYTES+1)
            if len(body)>MAX_POLICY_BYTES: _reject()
        finally: os.close(fd)
    finally: os.close(directory)
    try:
        return _policy(json.loads(body,object_pairs_hook=_unique,
                                  parse_constant=lambda _: _reject()))
    except Exception:
        _reject()


def review_authorizer(policy):
    policy=_policy(policy)

    def authorize(request,snapshot):
        verify_execution_principal()
        checked=_policy(policy)
        if (request.model_dump()!=checked.request.model_dump()
                or snapshot.id!=checked.request.request_id
                or snapshot.issuer!=checked.issuer or snapshot.subject!=checked.subject
                or snapshot.submission_fingerprint!=checked.submission_fingerprint): _reject()
        return REVIEWER

    return authorize


def execute(args):
    verify_execution_principal()
    policy=load_review_enrollment(args.enrollment)
    if any(os.environ.get(key) for key in ('PGHOSTADDR','PGSERVICE','PGSERVICEFILE','PGOPTIONS')): _reject()
    url=selected_database_url(args.database_env)
    if (url.host!=policy.database_host or url.port!=policy.database_port
            or url.database!=policy.database_name): _reject()
    engine=create_engine(url,hide_parameters=True,echo=False,connect_args={"connect_timeout":3})

    @event.listens_for(engine,'connect')
    def local_peer(connection,connection_record):
        if connection.info.hostaddr!='127.0.0.1': _reject()

    try:
        with Session(engine) as session:
            return review_verification_request(session,policy.request,
                                               authorize=review_authorizer(policy))
    finally: engine.dispose()


class _Parser(argparse.ArgumentParser):
    def error(self,message):
        _reject()


def main(argv=None):
    parser=_Parser(description=__doc__)
    parser.add_argument('--enrollment',required=True)
    parser.add_argument('--database-env',required=True)
    parser.add_argument('--apply',required=True,action='store_true')
    try:
        receipt=execute(parser.parse_args(argv))
        print(json.dumps(dict(request_id=str(receipt.request_id),review_id=receipt.review_id,
                              state=receipt.decision,version=receipt.resulting_version)))
        return 0
    except Exception:
        print('Verification review failed; no success confirmed. Inspect durable evidence '
              'with the original command reference before retrying.',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
