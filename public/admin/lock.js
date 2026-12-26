/* 오늘의 득템 — 관리자 간편 잠금 (정적 페이지 · 개인정보/결제키 없음)
 * - 비밀번호 원문은 어디에도 두지 않고 SHA-256 해시값만 비교합니다 (Web Crypto API).
 * - 잠금 해제 상태는 같은 탭의 sessionStorage 에만 유지되고, 탭을 닫으면 다시 잠깁니다.
 * - head 에서 동기 실행되어 첫 화면부터 잠금 상태를 적용합니다.
 */
(function () {
  'use strict';

  var HASH_HEX = '9af15b336e6a9619928537df30b2e6a2376569fcf9d7e773eccede65606529a0';
  var STORE_KEY = 'dailydeal_admin_lock_v1';
  var UNLOCKED_VALUE = 'ok';
  var root = document.documentElement;

  function inSessionUnlocked() {
    try { return window.sessionStorage.getItem(STORE_KEY) === UNLOCKED_VALUE; } catch (e) { return false; }
  }
  function markUnlockedInSession() {
    try { window.sessionStorage.setItem(STORE_KEY, UNLOCKED_VALUE); } catch (e) { /* 저장소 불가 시 이번 화면에서만 열림 */ }
  }
  function applyLockState(unlocked) {
    if (unlocked) { root.classList.remove('admin-locked'); }
    else { root.classList.add('admin-locked'); }
  }

  // 첫 화면이 그려지기 전에 잠금 상태를 먼저 반영
  applyLockState(inSessionUnlocked());

  function toHex(buffer) {
    var bytes = new Uint8Array(buffer);
    var out = '';
    for (var i = 0; i < bytes.length; i++) {
      var h = bytes[i].toString(16);
      out += h.length === 1 ? '0' + h : h;
    }
    return out;
  }
  function sha256Hex(text) {
    var data = new TextEncoder().encode(text);
    return window.crypto.subtle.digest('SHA-256', data).then(toHex);
  }

  function init() {
    var form = document.getElementById('admin-lock-form');
    var input = document.getElementById('admin-lock-input');
    var msg = document.getElementById('admin-lock-msg');
    var main = document.getElementById('admin-content');
    if (!form || !input) { return; }

    if (inSessionUnlocked()) {
      applyLockState(true);
      if (main) { main.removeAttribute('inert'); main.removeAttribute('aria-hidden'); }
      return;
    }

    // 잠금 중에는 뒤쪽 관리자 화면을 키보드·보조기기에서도 감춥니다.
    if (main) {
      main.setAttribute('inert', '');
      main.setAttribute('aria-hidden', 'true');
    }

    function showMsg(text) { if (msg) { msg.textContent = text; } }

    function unlock() {
      markUnlockedInSession();
      applyLockState(false);
      if (main) { main.removeAttribute('inert'); main.removeAttribute('aria-hidden'); }
      input.value = '';
      showMsg('');
      if (typeof window.dailydealAdminUnlocked === 'function') {
        try { window.dailydealAdminUnlocked(); } catch (e) { /* ignore */ }
      }
    }

    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var value = String(input.value || '').trim();
      if (!value) {
        showMsg('비밀번호를 입력해 주세요.');
        input.focus();
        return;
      }
      if (!window.crypto || !window.crypto.subtle || typeof TextEncoder === 'undefined') {
        showMsg('이 브라우저에서는 잠금 해제를 확인할 수 없어요. HTTPS 주소에서 다시 시도해 주세요.');
        return;
      }
      showMsg('');
      sha256Hex(value).then(function (hex) {
        if (hex === HASH_HEX) {
          unlock();
        } else {
          showMsg('비밀번호가 맞지 않아요. 다시 입력해 주세요.');
          input.value = '';
          input.focus();
        }
      }).catch(function () {
        showMsg('확인 중 문제가 생겼어요. 잠시 후 다시 시도해 주세요.');
      });
    });

    input.addEventListener('input', function () { showMsg(''); });

    try {
      if (window.matchMedia && window.matchMedia('(pointer: fine)').matches) { input.focus(); }
    } catch (e) { /* ignore */ }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
