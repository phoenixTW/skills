const config = require('./playwright.config.cjs');
module.exports = { ...config, testMatch: 'quote.api.spec.cjs' };
