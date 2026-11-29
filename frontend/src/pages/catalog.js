import {heading, panel} from '../components/common/heading.js';
import {records} from '../components/common/records.js';
import {claimStatusLabels} from '../constants/workflow.js';
import {date, esc} from '../utils/dom.js';
import {submit} from '../hooks/submit.js';

let requestKey = '';

function claimBadge(status) {
  const state = status === 'registered' ? 'complete' : status === 'expired' ? 'failed' : 'running';
  return `<span class="status" data-state="${esc(state)}">${esc(claimStatusLabels[status] || status)}</span>`;
}

function segmentText(claim) {
  return `${claim.start_no} – ${claim.end_no}（${claim.quantity} 个连号）`;
}

function registrationDraft(claim) {
  const rows = [];
  for (let number = claim.start_no; number <= claim.end_no; number += 1) {
    rows.push({number, title: '', available_copies: 1});
  }
  return JSON.stringify(rows, null, 2);
}

export function catalogPage(state, identity) {
  const claims = state.claims || [];
  const selected = claims.find(row => row.id === identity) || claims[0];
  const isOperator = state.session.role === 'operator';
  const rows = claims.map(row => [
    `<a href="#catalog/${row.id}">${esc(segmentText(row))}</a>`,
    claimBadge(row.status),
    esc(row.owner),
    esc(date(row.expires_at)),
    esc(date(row.registered_at || '—')),
  ]);

  let detail = '<h2>领号单</h2><p class="empty">还没有领号单。经办员可在左侧领取第一段连续空号。</p>';
  if (selected) {
    const canRegister = isOperator && selected.status === 'held';
    detail = `<h2>领号单 #${esc(selected.id)}</h2>
      <dl>
        <dt>领到号段</dt><dd><strong>${esc(segmentText(selected))}</strong></dd>
        <dt>申请区间</dt><dd>${esc(selected.window_start)} – ${esc(selected.window_end)}</dd>
        <dt>登记状态</dt><dd>${claimBadge(selected.status)}</dd>
        <dt>截止时间</dt><dd>${esc(date(selected.expires_at))}</dd>
        <dt>登记时间</dt><dd>${esc(date(selected.registered_at || '—'))}</dd>
        <dt>幂等键</dt><dd><code>${esc(selected.request_key)}</code></dd>
      </dl>
      ${selected.status === 'expired' ? '<p class="error">该领号单已过登记截止时间，不能补登；其号段已可再次发放。</p>' : ''}
      ${selected.status === 'registered' ? '<p class="note">整段已登记，曲谱已进入借阅目录。</p>' : ''}
      ${canRegister ? `
      <form id="register-form" data-claim="${esc(selected.id)}">
        <label class="field">整段登记明细（每个编号须填非空谱名，可借份数 0–9999）
          <textarea name="scores" rows="9" spellcheck="false">${esc(registrationDraft(selected))}</textarea>
        </label>
        <div class="actions form-actions"><button>提交整段登记</button></div>
      </form>` : ''}`;
  }

  const allocate = isOperator ? `
    <form id="claim-form">
      <div class="field-grid">
        <label class="field"><span>起始编号（含）</span><input name="start_no" type="number" min="1" max="999999999" value="2000" required></label>
        <label class="field"><span>结束编号（含）</span><input name="end_no" type="number" min="1" max="999999999" value="2999" required></label>
        <label class="field"><span>领取个数</span><input name="quantity" type="number" min="1" max="10000" value="5" required></label>
        <label class="field"><span>领号单幂等键</span><input name="request_key" value="${esc(requestKey)}" readonly>
          <small>同一领号单重试复用此键，不会重复发号。</small></label>
      </div>
      <div class="actions form-actions"><button>领取最靠前连续空号</button>
        <button type="button" class="secondary" id="new-key">重新生成幂等键</button></div>
    </form>` : '<p class="note">仅经办员可领号与登记。</p>';

  return `${heading('领号编目', '按起止编号与个数领取最靠前的连续空号；已登记与已领未到期号段均计占用，找号基于区间集合，不逐页扫目录。')}
    <div class="spread">
      <section>${panel('领取连续空号', allocate)}
        ${panel('领号单目录', records(['领到号段', '登记状态', '经办', '截止时间', '登记时间'], rows, '暂无领号单。'))}</section>
      <aside class="brief">${detail}</aside>
    </div>
    ${panel('借阅目录查询（整段登记后可查）', `
      <form id="search-form" class="field-grid">
        <label class="field"><span>起始编号</span><input name="start_no" type="number" min="1" value="2000"></label>
        <label class="field"><span>结束编号</span><input name="end_no" type="number" min="1" value="2999"></label>
        <div class="actions form-actions"><button>查询曲谱</button></div>
      </form>
      <div id="search-result"><p class="note">提交区间后显示已登记曲谱，未登记编号自动跳过。</p></div>`)}`;
}

function searchTable(data) {
  if (!data.total) return '<p class="empty">该区间内没有已登记曲谱。</p>';
  const body = data.items.map(item => [
    esc(item.number), esc(item.title), esc(item.available_copies),
    item.available_copies > 0 ? '可拣配' : '候补', esc(item.claim_id),
  ]);
  return `<p class="note">命中 ${esc(data.total)} 种，可拣配 ${esc(data.lendable)} 种。</p>`
    + records(['曲谱编号', '谱名', '可借份数', '借阅判定', '来源领号单'], body);
}

export function bindCatalog(state, api, fail, refresh) {
  const ensureKey = async () => {
    if (!requestKey) {
      const data = await api('/catalog/request-key');
      requestKey = data.request_key;
    }
    const input = document.querySelector('#claim-form input[name="request_key"]');
    if (input) input.value = requestKey;
  };
  void ensureKey().catch(fail);

  document.getElementById('new-key')?.addEventListener('click', async () => {
    const data = await api('/catalog/request-key');
    requestKey = data.request_key;
    await ensureKey();
  });

  submit('claim-form', async data => {
    const payload = {
      start_no: Number(data.get('start_no')),
      end_no: Number(data.get('end_no')),
      quantity: Number(data.get('quantity')),
      request_key: data.get('request_key'),
    };
    const result = await api('/catalog/claims', {method: 'POST', data: payload});
    if (!result.reused) {
      const key = await api('/catalog/request-key');
      requestKey = key.request_key;
    }
    await refresh();
    if (result.claim?.id) location.hash = `#catalog/${result.claim.id}`;
  }, fail);

  submit('register-form', async data => {
    const form = document.getElementById('register-form');
    const claimId = form?.dataset.claim;
    let scores;
    try {
      scores = JSON.parse(data.get('scores'));
    } catch {
      fail(new Error('登记明细不是合法 JSON，请检查格式。'));
      return;
    }
    await api(`/catalog/claims/${claimId}/register`, {method: 'POST', data: {scores}});
    await refresh();
  }, fail);

  submit('search-form', async data => {
    const params = new URLSearchParams({
      start_no: data.get('start_no'),
      end_no: data.get('end_no'),
    });
    const result = await api(`/catalog/scores?${params.toString()}`);
    document.getElementById('search-result').innerHTML = searchTable(result);
  }, fail);
}
