// Hash de verificação: zI4yS0FBq4V8cxXhmVYH5pDJ9074U33K+InPixLSids=

// Código para verificar a integridade dos scripts
(function() {
  // Versão do código (altere sempre que atualizar qualquer script)
  const CODE_VERSION = '{{ request.csp_nonce }}';
  
  // Função para calcular o hash de um texto
  async function calculateHash(text) {
    const encoder = new TextEncoder();
    const data = encoder.encode(text);
    const hashBuffer = await crypto.subtle.digest('SHA-256', data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
  }

  // Verificar se o script foi modificado
  function checkIntegrity() {
    // Observar mudanças no DOM
    const observer = new MutationObserver(function(mutations) {
      mutations.forEach(function(mutation) {
        if (mutation.type === 'childList' && mutation.addedNodes.length > 0) {
          for (let i = 0; i < mutation.addedNodes.length; i++) {
            const node = mutation.addedNodes[i];
            if (node.tagName === 'SCRIPT' && !node.hasAttribute('nonce')) {
              console.error('Tentativa de injeção de script detectada!');
              node.remove();
            }
          }
        }
      });
    });

    // Iniciar observação
    observer.observe(document, {
      childList: true,
      subtree: true
    });

    // Verificar scripts já carregados
    const scripts = document.querySelectorAll('script');
    scripts.forEach(script => {
      if (!script.hasAttribute('nonce') && !script.hasAttribute('integrity-checked')) {
        console.warn('Script sem nonce detectado:', script.src || 'inline script');
        script.setAttribute('integrity-checked', 'true');
      }
    });
  }

  // Executar verificação quando o DOM estiver pronto
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', checkIntegrity);
  } else {
    checkIntegrity();
  }

  // Bloquear ferramentas de desenvolvedor
  document.addEventListener('keydown', function(e) {
    // Bloquear F12, Ctrl+Shift+I, Ctrl+Shift+J, Ctrl+U
    if (
      e.key === 'F12' || 
      (e.ctrlKey && e.shiftKey && (e.key === 'I' || e.key === 'J' || e.key === 'C')) || 
      (e.ctrlKey && e.key === 'U')
    ) {
      e.preventDefault();
      return false;
    }
  });

  // Detectar se o DevTools está aberto
  function detectDevTools() {
    const widthThreshold = window.outerWidth - window.innerWidth > 160;
    const heightThreshold = window.outerHeight - window.innerHeight > 160;
    
    if (widthThreshold || heightThreshold) {
      document.body.innerHTML = '<div style="text-align:center;padding:50px;"><h1>Acesso Bloqueado</h1><p>As ferramentas de desenvolvedor não são permitidas neste site.</p></div>';
    }
  }

  // Verificar periodicamente
  setInterval(detectDevTools, 1000);
  window.addEventListener('resize', detectDevTools);

  // Enviar para o backend o código de integridade
  function sendIntegrityCheck() {
    try {
      const timestamp = Date.now();
      const checksum = CODE_VERSION + "-" + timestamp;
      
      fetch('/api/verify-integrity', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Requested-With': 'XMLHttpRequest',
          'X-CSRF-Token': document.querySelector('input[name="csrf_token"]')?.value || ''
        },
        body: JSON.stringify({
          timestamp: timestamp,
          checksum: checksum,
          userAgent: navigator.userAgent,
          screenWidth: window.screen.width,
          screenHeight: window.screen.height
        })
      })
      .then(response => {
        if (!response.ok) {
          throw new Error('Falha na verificação de integridade');
        }
        return response.json();
      })
      .then(data => {
        if (!data.valid) {
          document.body.innerHTML = '<div style="text-align:center;padding:50px;"><h1>Alerta de Segurança</h1><p>Possível tentativa de adulteração detectada.</p></div>';
        }
      })
      .catch(error => {
        console.error('Erro na verificação:', error);
      });
    } catch(e) {
      // Silenciar erros para não expor informações
    }
  }

  // Verificar integridade a cada 30 segundos
  setTimeout(sendIntegrityCheck, 2000); // Primeira verificação
  setInterval(sendIntegrityCheck, 30000); // Verificações subsequentes
  
  console.log('Verificação de integridade ativada - v' + CODE_VERSION);
})();
