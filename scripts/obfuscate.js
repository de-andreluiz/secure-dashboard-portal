const fs = require('fs');
const path = require('path');
const JavaScriptObfuscator = require('javascript-obfuscator');
const crypto = require('crypto');
const { execSync } = require('child_process');

const filesToObfuscate = [
  { 
    input: path.join(__dirname, '../app/static/js/scripts.js'),
    output: path.join(__dirname, '../app/static/dist/js/scripts.min.js')
  },
  { 
    input: path.join(__dirname, '../app/static/js/integrity_check.js'),
    output: path.join(__dirname, '../app/static/dist/js/integrity_check.min.js')
  },
  { 
    input: path.join(__dirname, '../app/static/js/configuracao.js'),
    output: path.join(__dirname, '../app/static/dist/js/configuracao.min.js')
  },
  { 
    input: path.join(__dirname, '../app/static/js/sw.js'),
    output: path.join(__dirname, '../app/static/js/sw.min.js')
  }
];

if (!fs.existsSync(path.join(__dirname, '../app/static/dist/js'))) {
  fs.mkdirSync(path.join(__dirname, '../app/static/dist/js'), { recursive: true });
}

const obfuscationOptions = {
  compact: true,
  controlFlowFlattening: true,
  controlFlowFlatteningThreshold: 0.75,
  deadCodeInjection: true,
  deadCodeInjectionThreshold: 0.4,
  debugProtection: true,
  debugProtectionInterval: 3000,
  disableConsoleOutput: false,
  identifierNamesGenerator: 'hexadecimal',
  log: false,
  numbersToExpressions: true,
  renameGlobals: false,
  selfDefending: true,
  simplify: true,
  splitStrings: true,
  splitStringsChunkLength: 10,
  stringArray: true,
  stringArrayCallsTransform: true,
  stringArrayCallsTransformThreshold: 0.75,
  stringArrayEncoding: ['base64', 'rc4'],
  stringArrayIndexShift: true,
  stringArrayRotate: true,
  stringArrayShuffle: true,
  stringArrayWrappersCount: 2,
  stringArrayWrappersChainedCalls: true,
  stringArrayWrappersParametersMaxCount: 4,
  stringArrayWrappersType: 'function',
  stringArrayThreshold: 0.75,
  transformObjectKeys: true,
  unicodeEscapeSequence: false
};

const swObfuscationOptions = {
  ...obfuscationOptions,
  debugProtection: true,
  debugProtectionInterval: 4000,
  selfDefending: true,
  stringArrayEncoding: ['rc4'],
  transformObjectKeys: true
};

function calculateHash(code) {
  return crypto.createHash('sha256').update(code).digest('hex').substring(0, 10);
}

function updateCodeHash(code, hash) {
  if (code.includes("const _0x1e4d = '")) {
    return code.replace(/const _0x1e4d = '[^']+';/, `const _0x1e4d = '${hash}';`);
  } else if (code.includes("const CODE_VERSION = '")) {
    return code.replace(/const CODE_VERSION = '[^']+';/, `const CODE_VERSION = '${hash}';`);
  }
  return code;
}

function addAntiDebuggingTechniques(code) {
  const antiDebugCode = `
// Anti-depuração adicional
(function() {
  setInterval(function() {
    const devtoolsOpen = /./;
    devtoolsOpen.toString = function() {
      console.clear();
      debugger;
      return '';
    }
    console.log('%c', devtoolsOpen);
  }, 1000);
  
  // Detecção de ferramentas de desenvolvedor via timing
  const begin = Date.now();
  debugger;
  const end = Date.now();
  if (end - begin > 100) {
    // Provável uso de depurador
    window.location.reload();
  }
})();
`;
  return antiDebugCode + code;
}

function generateBuildID() {
  return crypto.randomBytes(8).toString('hex') + Date.now().toString(36);
}

const buildID = generateBuildID();

filesToObfuscate.forEach(file => {
  try {
    console.log(`Ofuscando ${file.input}...`);
    
    let code = fs.readFileSync(file.input, 'utf8');
    
    const codeHash = calculateHash(code);
    console.log(`Hash do código: ${codeHash}`);
    
    code = updateCodeHash(code, codeHash);
    
    if (!file.input.includes('sw.js')) {
      code = addAntiDebuggingTechniques(code);
    }
    
    const options = file.input.includes('sw.js') ? swObfuscationOptions : obfuscationOptions;
    
    const obfuscatedCode = JavaScriptObfuscator.obfuscate(code, options).getObfuscatedCode();
    
    const finalCode = `/* Build: ${buildID} */\n${obfuscatedCode}`;
    
    fs.writeFileSync(file.output, finalCode, 'utf8');
    
    console.log(`Código ofuscado salvo em ${file.output}`);
  } catch (error) {
    console.error(`Erro ao ofuscar ${file.input}:`, error);
  }
});

console.log('Processo de ofuscação concluído.');
console.log(`Build ID: ${buildID}`); 