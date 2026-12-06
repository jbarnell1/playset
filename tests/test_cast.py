

def test_stopping_a_speaker_search_leaves_the_shared_discovery_service_open():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from playset_hub.cast import stop_browser

    zc_browser, host = MagicMock(), SimpleNamespace(stop=MagicMock())
    stop_browser(SimpleNamespace(_zc_browser=zc_browser, host_browser=host))
    zc_browser.cancel.assert_called_once()
    host.stop.set.assert_called_once()
    zc_browser.zc.close.assert_not_called()


def test_a_closed_discovery_service_is_replaced(monkeypatch):
    from types import SimpleNamespace

    from playset_hub import net

    monkeypatch.setattr(net, "_zeroconf", SimpleNamespace(done=True))
    fresh = net.shared_zeroconf()
    try:
        assert not fresh.done
    finally:
        fresh.close()
        monkeypatch.setattr(net, "_zeroconf", None)
