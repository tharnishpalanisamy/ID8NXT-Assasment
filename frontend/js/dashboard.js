/* Dashboard rendering and interaction. KPI math stays in the backend. */
(function attachPulseOpsDashboard(global) {
  'use strict';

  const api = global.PulseOpsApi;
  const state = { services: [], selectedService: '', overview: null };
  const $ = (selector) => document.querySelector(selector);

  const numberFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 });
  const decimalFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
  const currencyFormat = new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (character) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[character]);
  }

  function displayPercent(value) {
    return value == null ? '—' : `${decimalFormat.format(value * 100)}%`;
  }

  function displayLatency(value) {
    return value == null ? '—' : `${numberFormat.format(value)} ms`;
  }

  function coverageText(coverage) {
    if (!coverage) return 'Coverage unavailable';
    return `${numberFormat.format(coverage.available_observations)} / ${numberFormat.format(coverage.expected_observations)} observations`;
  }

  function setSourceStatus(available, label) {
    const pill = $('#source-status');
    pill.className = `status-pill ${available == null ? 'status-loading' : available ? 'status-available' : 'status-unavailable'}`;
    $('#source-status-text').textContent = label;
  }

  function renderUnavailableKpis() {
    const container = $('#overview-content');
    container.dataset.state = 'ready';
    container.innerHTML = '<div class="empty-overview" role="status"><strong>Overview unavailable</strong><span>The dataset source is not available. Retry after restoring the dataset.</span></div>';
  }

  function renderKpis(overview) {
    const container = $('#overview-content');
    container.dataset.state = 'ready';
    if (!overview || overview.overall == null) {
      renderUnavailableKpis();
      return;
    }

    const kpi = overview.overall;
    const adjustment = Number(kpi.negative_cost_adjustments);
    const adjustmentLabel = adjustment < 0 ? `Adjustment ${currencyFormat.format(adjustment)}` : `Adjustments ${currencyFormat.format(adjustment)}`;
    container.innerHTML = `
      <article class="kpi-card"><span class="kpi-label">Total requests</span><strong class="kpi-value">${numberFormat.format(kpi.total_requests)}</strong><span class="kpi-foot">Across available observations</span></article>
      <article class="kpi-card"><span class="kpi-label">Weighted error rate</span><strong class="kpi-value">${displayPercent(kpi.weighted_error_rate)}</strong><span class="kpi-foot">${numberFormat.format(kpi.total_errors)} errors · request-weighted</span></article>
      <article class="kpi-card"><span class="kpi-label">Valid usage cost</span><strong class="kpi-value">${currencyFormat.format(kpi.total_valid_usage_cost)}</strong><span class="kpi-foot"><span class="negative-adjustment">${escapeHtml(adjustmentLabel)}</span> · shown separately</span></article>
      <article class="kpi-card"><span class="kpi-label">Average daily p95</span><strong class="kpi-value">${displayLatency(kpi.average_daily_p95_ms)}</strong><span class="kpi-foot">${escapeHtml(coverageText(kpi.latency_coverage))}</span></article>`;
  }

  function countLabel(count, singular, plural = `${singular}s`) {
    return `${numberFormat.format(count)} ${count === 1 ? singular : plural}`;
  }

  function renderQuality(quality) {
    const container = $('#quality-content');
    container.dataset.state = 'ready';
    const notes = [];
    const collisionCount = quality.service_name_collisions.length;
    const issueCount = quality.validation_issues.length;
    const duplicateCount = quality.excluded_duplicates.length;
    const latencyCount = quality.null_latency_records.length;
    const negativeCount = quality.negative_cost_records.length;
    const missingCount = quality.missing_observations.length;

    if (!quality.source_available) {
      notes.push({ tone: 'danger', text: 'Dataset source unavailable. No global metrics are shown.' });
    } else if (quality.validation_issues.length === 0 && duplicateCount === 0 && collisionCount === 0 && latencyCount === 0 && negativeCount === 0 && missingCount === 0) {
      notes.push({ tone: 'success', text: 'No data-quality issues reported.' });
    }
    if (issueCount) notes.push({ tone: 'danger', text: `${countLabel(issueCount, 'invalid record')} excluded during validation.` });
    if (duplicateCount) notes.push({ tone: 'warning', text: `${countLabel(duplicateCount, 'exact duplicate')} excluded.` });
    quality.service_name_collisions.forEach((collision) => {
      const names = collision.original_names.map(escapeHtml).join(' / ');
      notes.push({ tone: 'warning', text: `Service identity is ambiguous: ${names} share the normalized key “${escapeHtml(collision.normalized_service)}”.` });
    });
    if (latencyCount) notes.push({ tone: 'warning', text: `${countLabel(latencyCount, 'record')} has no p95 latency; missing values remain unfilled.` });
    if (negativeCount) notes.push({ tone: 'warning', text: `${countLabel(negativeCount, 'negative cost adjustment')} kept separate from usage cost.` });
    if (missingCount) notes.push({ tone: 'warning', text: `${countLabel(missingCount, 'service/date observation')} missing from the dataset.` });
    container.innerHTML = notes.map((note) => `<div class="quality-note ${note.tone}"><span class="note-mark" aria-hidden="true">${note.tone === 'danger' ? '!' : note.tone === 'success' ? '✓' : 'i'}</span><span>${note.text}</span></div>`).join('');
  }

  function showError(container, message, retryName) {
    container.dataset.state = 'error';
    container.innerHTML = `<p class="panel-message error" role="alert">${escapeHtml(message)}<button class="retry-inline" type="button" data-retry="${escapeHtml(retryName)}">Retry</button></p>`;
  }

  function showEmpty(container, title, description) {
    container.dataset.state = 'empty';
    container.innerHTML = `<div class="panel-message"><div class="empty-state-title">${escapeHtml(title)}</div><p class="empty-state-copy">${escapeHtml(description)}</p></div>`;
  }

  function renderServices(payload) {
    const container = $('#services-content');
    container.dataset.state = 'ready';
    state.services = payload.services;
    renderServiceOptions(payload.services);
    if (!payload.services.length) {
      if (state.overview && !state.overview.data_quality.source_available) {
        showEmpty(container, 'Dataset unavailable', 'Service summaries cannot be shown until the dataset source is available.');
      } else {
        showEmpty(container, 'No service observations', 'The dataset is available, but it contains no valid service records.');
      }
      return;
    }

    const rows = payload.services.map((service) => {
      return `<tr>
        <td><span class="service-name">${escapeHtml(service.normalized_service)}</span>${service.observed_days < service.latency_coverage.expected_observations ? '<span class="cell-subtle">Partial date coverage</span>' : ''}</td>
        <td>${numberFormat.format(service.total_requests)}</td>
        <td><span class="rate-chip">${displayPercent(service.weighted_error_rate)}</span><span class="cell-subtle">${numberFormat.format(service.total_errors)} errors</span></td>
        <td>${displayLatency(service.average_daily_p95_ms)}</td>
        <td>${displayLatency(service.maximum_daily_p95_ms)}</td>
        <td>${currencyFormat.format(service.valid_usage_cost)}${service.negative_cost_adjustments < 0 ? `<span class="cell-subtle">Adj. ${currencyFormat.format(service.negative_cost_adjustments)}</span>` : ''}</td>
        <td>${numberFormat.format(service.observed_days)}</td>
        <td class="coverage">${escapeHtml(coverageText(service.latency_coverage))}</td>
      </tr>`;
    }).join('');
    container.innerHTML = `<table><thead><tr><th>Service</th><th>Requests</th><th>Error rate</th><th>Avg p95</th><th>Max p95</th><th>Valid cost</th><th>Days</th><th>Latency coverage</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function renderServiceOptions(services) {
    const select = $('#service-filter');
    if (!services.length) {
      select.innerHTML = '<option value="">No services available</option>';
      select.disabled = true;
      $('#usage-retry').disabled = true;
      return;
    }
    const prior = state.selectedService;
    select.innerHTML = services.map((service) => `<option value="${escapeHtml(service.normalized_service)}">${escapeHtml(service.normalized_service)}</option>`).join('');
    select.disabled = false;
    select.value = services.some((service) => service.normalized_service === prior) ? prior : services[0].normalized_service;
    state.selectedService = select.value;
    $('#usage-retry').disabled = false;
    loadUsage(state.selectedService);
  }

  function alertTone(kind) {
    if (kind === 'error_rate_threshold') return 'alert-danger';
    if (kind === 'latency_threshold') return 'alert-warning';
    return 'alert-warning';
  }

  function alertLabel(kind) {
    return ({
      error_rate_threshold: 'Error rate threshold',
      latency_threshold: 'Latency threshold',
      deterioration: 'Deterioration',
    })[kind] || 'Operational alert';
  }

  function detailText(details) {
    const parts = [];
    if (details.error_rate != null) parts.push(`Error rate ${displayPercent(details.error_rate)}`);
    if (details.p95_ms != null) parts.push(`p95 ${displayLatency(details.p95_ms)}`);
    if (details.previous_date) parts.push(`Previous observation ${details.previous_date}`);
    if (details.changes) {
      if (details.changes.error_rate) parts.push(`Error rate +${decimalFormat.format(details.changes.error_rate.increase_percentage_points)} pp`);
      if (details.changes.p95_ms) parts.push(`p95 +${decimalFormat.format(details.changes.p95_ms.increase_percent)}%`);
    }
    return parts.join(' · ');
  }

  function renderAlerts(payload) {
    const container = $('#alerts-content');
    container.dataset.state = 'ready';
    if (!payload.alerts.length) {
      if (state.overview && !state.overview.data_quality.source_available) {
        showEmpty(container, 'Dataset unavailable', 'Alerts cannot be assessed until the dataset source is available.');
      } else {
        showEmpty(container, 'No active alerts', 'No threshold breaches or deterioration alerts were returned for the observed data.');
      }
      return;
    }
    container.innerHTML = payload.alerts.map((alert) => `<article class="alert-row ${alertTone(alert.kind)}">
      <span class="alert-bar" aria-hidden="true"></span>
      <div><span class="alert-service">${escapeHtml(alert.normalized_service)}</span><span class="alert-kind">${escapeHtml(alertLabel(alert.kind))}</span></div>
      <time class="alert-date" datetime="${escapeHtml(alert.date)}">${escapeHtml(alert.date)}</time>
      <div class="alert-message">${escapeHtml(alert.message)}</div>
      <div class="alert-detail">${escapeHtml(detailText(alert.details))}</div>
    </article>`).join('');
  }

  function renderUsage(payload) {
    const container = $('#usage-content');
    container.dataset.state = 'ready';
    const records = payload.records;
    if (!records.length) {
      showEmpty(container, 'No activity records', 'There are no daily records for this service.');
      return;
    }
    const rows = records.map((record) => `<tr>
      <td>${escapeHtml(record.date)}</td><td><span class="service-name">${escapeHtml(record.service)}</span></td>
      <td>${escapeHtml(record.region)}</td><td>${numberFormat.format(record.requests)}</td>
      <td>${numberFormat.format(record.errors)}</td><td>${displayLatency(record.p95_ms)}</td>
      <td>${currencyFormat.format(record.cost_usd)}</td>
    </tr>`).join('');
    container.innerHTML = `<table><thead><tr><th>Date</th><th>Source service name</th><th>Region</th><th>Requests</th><th>Errors</th><th>p95</th><th>Cost</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  async function loadOverview() {
    const container = $('#overview-content');
    const qualityContainer = $('#quality-content');
    try {
      const overview = await api.getOverview();
      state.overview = overview;
      const available = overview.data_quality.source_available;
      setSourceStatus(available, available ? 'Dataset available' : 'Dataset unavailable');
      renderKpis(overview);
      renderQuality(overview.data_quality);
      if (!available) {
        renderServices({ services: [] });
        renderAlerts({ alerts: [] });
      }
    } catch (error) {
      setSourceStatus(null, 'Status unavailable');
      showError(container, error.message, 'overview');
      showError(qualityContainer, error.message, 'overview');
    }
  }

  async function loadServices() {
    const container = $('#services-content');
    try {
      const payload = await api.getServices();
      renderServices(payload);
    } catch (error) {
      showError(container, error.message, 'services');
      const select = $('#service-filter');
      select.innerHTML = '<option value="">Could not load services</option>';
      select.disabled = true;
    }
  }

  async function loadAlerts() {
    const container = $('#alerts-content');
    try {
      renderAlerts(await api.getAlerts());
    } catch (error) {
      showError(container, error.message, 'alerts');
    }
  }

  async function loadUsage(service) {
    const container = $('#usage-content');
    if (!service) {
      showEmpty(container, 'No service selected', 'Choose an available service to load its daily records.');
      return;
    }
    state.selectedService = service;
    container.dataset.state = 'loading';
    container.innerHTML = '<p class="panel-message loading-message"><span class="spinner" aria-hidden="true"></span>Loading daily activity…</p>';
    $('#usage-retry').disabled = false;
    try {
      renderUsage(await api.getUsage(service));
    } catch (error) {
      showError(container, error.message, 'usage');
    }
  }

  function retry(name) {
    if (name === 'overview') loadOverview();
    if (name === 'services') loadServices();
    if (name === 'alerts') loadAlerts();
    if (name === 'usage') loadUsage(state.selectedService);
  }

  document.addEventListener('change', (event) => {
    if (event.target.id === 'service-filter') loadUsage(event.target.value);
  });
  document.addEventListener('click', (event) => {
    const retryButton = event.target.closest('[data-retry]');
    if (retryButton) retry(retryButton.dataset.retry);
    if (event.target.closest('#usage-retry')) loadUsage(state.selectedService);
  });

  function start() {
    loadOverview();
    loadServices();
    loadAlerts();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})(window);
