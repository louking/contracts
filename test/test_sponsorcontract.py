'''
test_sponsorcontract - test SponsorContract post-hook error handling
=========================================================
'''

# pypi
import pytest

# homegrown
from contracts.views.admin.sponsorcontract import SponsorContract
from contracts.dbmodel import (
    db, Sponsor, SponsorRace, Client, State, SponsorLevel, SponsorRaceDate,
    STATE_CONTRACT_SENT,
)


@pytest.fixture
def sponsorship(bare_dbapp):
    state = State(state=STATE_CONTRACT_SENT, description='contract sent')
    race = SponsorRace(race='Test Sponsor Race', raceshort='TSR')
    client = Client(client='Acme Inc', contactFirstName='Jo', contactLastName='Smith',
                    contactEmail='jo@example.com')
    level = SponsorLevel(level='Gold', couponcount=0)
    db.session.add_all([state, race, client, level])
    db.session.commit()
    sponsor = Sponsor(race=race, client=client, raceyear=2026, amount=500, state=state, level=level)
    db.session.add(sponsor)
    db.session.commit()
    return sponsor


def make_contract_view(sponsorship):
    view = SponsorContract.__new__(SponsorContract)
    view._responsedata = [{'rowid': sponsorship.id}]
    view.responsekeys = {}
    return view


@pytest.mark.parametrize('action', ['sendcontract', 'resendcontract'])
def test_posthook_missing_race_date_reports_error(sponsorship, action):
    view = make_contract_view(sponsorship)
    form = {
        'addlaction': action,
        'data[{}][id]'.format(sponsorship.id): str(sponsorship.id),
    }

    view.editor_method_posthook(form)

    assert 'popup' in view.responsekeys
    assert 'Contract was not sent' in view.responsekeys['popup']
    assert '2026: race date not defined for Test Sponsor Race' in view.responsekeys['popup']
    db.session.expire_all()
    sponsor = Sponsor.query.filter_by(id=sponsorship.id).one()
    assert sponsor.dateagreed is None
    assert sponsor.state.state == STATE_CONTRACT_SENT


def test_posthook_with_race_date_reaches_contract_build(sponsorship, bare_dbapp):
    racedate = SponsorRaceDate(race_id=sponsorship.race_id, raceyear=sponsorship.raceyear,
                               racedate='2026-06-01', raceloc='Somewhere', beneficiary='Charity')
    db.session.add(racedate)
    db.session.commit()

    bare_dbapp.config['CONTRACTS_DB_FOLDER'] = 'test-folder'
    view = make_contract_view(sponsorship)
    form = {
        'addlaction': 'resendcontract',
        'data[{}][id]'.format(sponsorship.id): str(sponsorship.id),
    }
    # resendcontract would go on to build the doc and send mail; stop at the
    # first call that needs the external services
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr('contracts.views.admin.sponsorcontract.ContractManager',
                   lambda *a, **k: (_ for _ in ()).throw(RuntimeError('reached-contract-build')))
        with pytest.raises(RuntimeError, match='reached-contract-build'):
            view.editor_method_posthook(form)

    assert 'popup' not in view.responsekeys
