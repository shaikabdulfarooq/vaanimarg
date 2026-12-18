(function () {
  'use strict';

  var API_BASE = (function () {
    var h = location.hostname;
    if (h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0') return 'http://localhost:8001';
    return window.location.origin;
  })();

  var LANG_MAP = { en: 'en-IN', te: 'te-IN', hi: 'hi-IN' };
  var DISPLAY = { en: 'English', te: 'Telugu (\u0c24\u0c46\u0c32\u0c3e\u0c17\u0c2d)', hi: 'Hindi (\u0939\u093f\u0928\u094d\u0926\u0940)' };

  var els = {
    micBtn: document.getElementById('micBtn'),
    stopBtn: document.getElementById('stopBtn'),
    langSel: document.getElementById('langSel'),
    statusChip: document.getElementById('statusChip'),
    recognizedText: document.getElementById('recognizedText'),
    detectedLang: document.getElementById('detectedLang'),
    assistantText: document.getElementById('assistantText'),
    intentText: document.getElementById('intentText'),
    historyList: document.getElementById('historyList'),
    emptyHistory: document.getElementById('emptyHistory'),
    errorBox: document.getElementById('errorBox'),
    hintBox: document.getElementById('hintBox'),
  };

  var sessionId = 'demo-' + String(Date.now()) + '-' + String(Math.random()).slice(2, 9);
  var recognition = null;
  var synth = window.speechSynthesis || null;
  var currentUtterance = null;
  var isListening = false;
  var selectedLang = 'en';
  var submitting = false;

  function setStatus(text, kind) {
    var chip = els.statusChip;
    if (!chip) return;
    chip.textContent = text;
    chip.className = 'chip' + (kind ? ' chip-' + kind : '');
  }

  function setError(show, msg) {
    if (!els.errorBox) return;
    if (show) {
      els.errorBox.textContent = msg || '';
      els.errorBox.hidden = false;
    } else {
      els.errorBox.hidden = true;
    }
  }

  function setHint(msg) {
    if (els.hintBox) els.hintBox.textContent = msg || '';
  }

  function escapeHtml(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function addHistory(role, text, lang) {
    if (!els.historyList || !els.emptyHistory) return;
    els.emptyHistory.hidden = true;
    var div = document.createElement('div');
    div.className = 'h-item';
    var who = role === 'user' ? 'You' : 'Assistant';
    var whoLang = lang === 'te' ? role === 'user' ? 'miru' : 'sahayak' : role === 'user' ? 'You' : 'Assistant';
    var label = role === 'user' ? 'You' : (lang === 'te' ? '\u0c38\u0c3e\u0c2a\u0c4d\u0c30\u0c15\u0c30' : lang === 'hi' ? '\u0905\u0928\u0941\u0926\u093e\u0915' : 'Assistant');
    div.innerHTML = '<span class="who">' + escapeHtml(label) + '</span><span class="text">' + escapeHtml(text) + '</span>';
    els.historyList.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function speak(text, lang) {
    stopSpeech();
    if (!synth) {
      setError(true, 'Speech synthesis is not supported in this browser.');
      return;
    }
    currentUtterance = new SpeechSynthesisUtterance(text);
    currentUtterance.lang = LANG_MAP[lang] || 'en-IN';
    currentUtterance.rate = 1;
    currentUtterance.onend = function () { currentUtterance = null; els.stopBtn.disabled = true; };
    currentUtterance.onerror = function (e) {
      console.warn('TTS error', e);
      currentUtterance = null;
      els.stopBtn.disabled = true;
    };
    els.stopBtn.disabled = false;
    synth.speak(currentUtterance);
  }

  function stopSpeech() {
    if (synth) synth.cancel();
    currentUtterance = null;
    els.stopBtn.disabled = true;
  }

  function updateFields(result, recognizedText) {
    if (recognizedText != null) {
      els.recognizedText.textContent = recognizedText;
    } else {
      els.recognizedText.textContent = result.recognizedText || '—';
    }
    els.detectedLang.textContent = result.detected_language || '—';
    els.assistantText.textContent = result.tts_text || result.message || '—';
    els.intentText.textContent = result.action || '—';
    setStatus('Ready', '');
    setError(false);
  }

  function handleResult(result) {
    if (submitting) return;
    submitting = true;
    setStatus('Processing', '');
    addHistory('user', result.recognizedText, result.detectedLanguage || selectedLang);
    var payload = {
      text: result.recognizedText,
      session_id: sessionId,
      language: result.detectedLanguage || selectedLang,
    };
    fetch(API_BASE + '/api/voice/text', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
      .then(function (resp) {
        if (!resp.ok) return resp.text().then(function (t) { throw new Error(t || resp.status); });
        return resp.json();
      })
      .then(function (data) {
        updateFields(data, result.recognizedText);
        addHistory('assistant', data.tts_text || data.message, data.detected_language || selectedLang);
        if (data.tts_text) {
          speak(data.tts_text, data.detected_language || selectedLang);
        } else if (data.message) {
          speak(data.message, data.detected_language || selectedLang);
        }
      })
      .catch(function (err) {
        setError(true, 'Backend error: ' + escapeHtml(err.message));
        setStatus('Error', '');
        speak('Could not reach the voice assistant backend. Is it running on ' + API_BASE + '?', 'en');
      })
      .finally(function () {
        submitting = false;
      });
  }

  function initRecognition() {
    var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError(true, 'Speech recognition is not supported in this browser. Use Chrome/Edge.');
      els.micBtn.disabled = true;
      return null;
    }
    var rec = new SpeechRecognition();
    rec.continuous = false;
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onstart = function () {
      isListening = true;
      els.micBtn.classList.add('listening');
      els.micBtn.textContent = '\u23F3 Listening\u2026';
      els.stopBtn.disabled = false;
      setStatus('Listening\u2026', '');
      setError(false);
      setHint('Speak now. Say something like "Take me to Kakinada."');
    };
    rec.onend = function () {
      isListening = false;
      els.micBtn.classList.remove('listening');
      els.micBtn.textContent = '\u23F0 Speak';
    };
    rec.onresult = function (event) {
      var transcript = '';
      for (var i = event.resultIndex; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      if (!transcript || !transcript.trim()) return;
      els.recognizedText.textContent = transcript;
      handleResult({ recognizedText: transcript, detectedLanguage: null });
    };
    rec.onerror = function (event) {
      isListening = false;
      els.micBtn.classList.remove('listening');
      els.micBtn.textContent = '\u23F0 Speak';
      setStatus('Error', '');
      var msg = 'Speech recognition error: ' + (event.error || 'unknown');
      if (event.error === 'not-allowed') msg = 'Microphone permission was denied. Please allow microphone access and reload.';
      else if (event.error === 'no-speech') msg = 'No speech was detected. Please try again.';
      else if (event.error === 'audio-capture') msg = 'No microphone found. Please connect a microphone.';
      setError(true, msg);
      setHint('');
    };
    return rec;
  }

  function startListening() {
    setError(false);
    if (isListening) {
      recognition.stop();
      return;
    }
    var langCode = selectedLang;
    recognition.lang = LANG_MAP[langCode] || 'en-IN';
    try {
      recognition.start();
    } catch (e) {
      setError(true, 'Could not start recognition: ' + escapeHtml(e.message));
    }
  }

  function selectLang(lang) {
    selectedLang = lang;
    els.langSel.value = lang;
    setHint('Response language set to ' + DISPLAY[lang] + '.');
  }

  document.addEventListener('DOMContentLoaded', function () {
    recognition = initRecognition();

    els.micBtn.addEventListener('click', function () { startListening(); });
    els.stopBtn.addEventListener('click', function () {
      stopSpeech();
      if (recognition && isListening) recognition.stop();
      els.stopBtn.disabled = true;
    });
    els.langSel.addEventListener('change', function () { selectLang(els.langSel.value); });

    if (recognition) setStatus('Ready\u2002\u2002(mic: Web Speech API)');
    else setStatus('ASR unsupported', '');
  });
})();
