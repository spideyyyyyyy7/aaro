'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('aaro', {
  call: (cmd, payload = {}) => ipcRenderer.invoke('aaro:call', cmd, payload),
  resize: (height) => ipcRenderer.send('aaro:resize', height),
  dragStart: () => ipcRenderer.send('aaro:drag-start'),
  dragMove: () => ipcRenderer.send('aaro:drag-move'),
  dragEnd: () => ipcRenderer.send('aaro:drag-end'),
  resetPosition: () => ipcRenderer.send('aaro:reset-pos'),
  getAutostart: () => ipcRenderer.invoke('aaro:get-autostart'),
  setAutostart: (enabled) => ipcRenderer.invoke('aaro:set-autostart', Boolean(enabled)),
  openExternal: (url) => ipcRenderer.send('aaro:open-external', url),
  quit: () => ipcRenderer.send('aaro:quit'),
  onEvent: (cb) => ipcRenderer.on('aaro:event', (_e, data) => cb(data)),
  onUi: (cb) => ipcRenderer.on('aaro:ui', (_e, data) => cb(data)),
  onOverlay: (cb) => ipcRenderer.on('aaro:overlay', (_e, data) => cb(data)),
  onDisplay: (cb) => ipcRenderer.on('aaro:display', (_e, info) => cb(info)),
  onState: (cb) => ipcRenderer.on('aaro:state', (_e, state) => cb(state)),
});
