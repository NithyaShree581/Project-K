const vscode = require('vscode')
const { createProjectKExtension } = require('./extension-core')

function activate(context) {
  createProjectKExtension(vscode).activate(context)
}

function deactivate() {}

module.exports = { activate, deactivate }
