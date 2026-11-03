const { contextBridge } = require('electron');
contextBridge.exposeInMainWorld('TTANative', { isApp: () => true, platform: process.platform });
