/* API transport and response error handling only. */
(function attachPulseOpsApi(global) {
  'use strict';

  const apiBase = (global.PULSEOPS_API_BASE || '').replace(/\/$/, '');

  async function request(path) {
    let response;
    try {
      response = await fetch(`${apiBase}${path}`, {
        headers: { Accept: 'application/json' },
        cache: 'no-store',
      });
    } catch (error) {
      throw new Error('Could not reach the API. Check that the service is running and try again.');
    }

    let payload;
    try {
      payload = await response.json();
    } catch (error) {
      throw new Error(`The API returned an unreadable response (${response.status}).`);
    }

    if (!response.ok) {
      const message = typeof payload.detail === 'string' ? payload.detail : `Request failed (${response.status}).`;
      const apiError = new Error(message);
      apiError.status = response.status;
      throw apiError;
    }
    return payload;
  }

  global.PulseOpsApi = Object.freeze({
    getOverview: () => request('/api/overview'),
    getServices: () => request('/api/services'),
    getUsage: (service) => {
      const query = service == null ? '' : `?service=${encodeURIComponent(service)}`;
      return request(`/api/usage${query}`);
    },
    getAlerts: () => request('/api/alerts'),
  });
})(window);
