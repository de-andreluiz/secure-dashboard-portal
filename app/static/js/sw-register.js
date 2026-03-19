/**
 * Registrador do Service Worker com fallbacks robustos
 */

// Verificar se o navegador suporta Service Workers
function registerServiceWorker() {
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/static/js/sw.js')
        .then(registration => {
          console.log('Service Worker registrado com sucesso:', registration.scope);
          
          // Verificar se há uma nova versão do Service Worker
          registration.addEventListener('updatefound', () => {
            const newWorker = registration.installing;
            
            newWorker.addEventListener('statechange', () => {
              if (newWorker.state === 'installed' && navigator.serviceWorker.controller) {
                // Há uma nova versão do Service Worker
                showUpdateNotification();
              }
            });
          });
        })
        .catch(error => {
          console.error('Erro ao registrar Service Worker:', error);
          // Fallback: continuar sem Service Worker
          enableOfflineFallbacks();
        });
        
      // Lidar com Service Worker já controlando a página
      if (navigator.serviceWorker.controller) {
        console.log('Esta página está sendo controlada por um Service Worker');
      }
      
      // Verificar atualizações do Service Worker periodicamente
      setInterval(() => {
        navigator.serviceWorker.ready.then(registration => {
          registration.update();
        });
      }, 60 * 60 * 1000); // Verificar a cada hora
    });
    
    // Lidar com mudanças de estado da conexão
    window.addEventListener('online', handleConnectionChange);
    window.addEventListener('offline', handleConnectionChange);
    
    // Verificar estado inicial da conexão
    handleConnectionChange();
  } else {
    console.log('Service Workers não são suportados neste navegador');
    // Fallback: continuar sem Service Worker
    enableOfflineFallbacks();
  }
}

// Lidar com mudanças no estado da conexão
function handleConnectionChange() {
  const isOnline = navigator.onLine;
  
  if (isOnline) {
    console.log('Aplicação online');
    document.body.classList.remove('offline-mode');
    
    // Sincronizar dados pendentes
    if (navigator.serviceWorker.controller) {
      navigator.serviceWorker.ready.then(registration => {
        if ('sync' in registration) {
          registration.sync.register('sync-data')
            .catch(error => console.error('Erro ao registrar sincronização:', error));
        }
      });
    }
  } else {
    console.log('Aplicação offline');
    document.body.classList.add('offline-mode');
    
    // Mostrar notificação offline
    showOfflineNotification();
  }
}

// Mostrar notificação de atualização disponível
function showUpdateNotification() {
  // Criar notificação apenas se ela ainda não existir
  if (!document.getElementById('update-notification')) {
    const notification = document.createElement('div');
    notification.id = 'update-notification';
    notification.className = 'update-notification';
    notification.innerHTML = `
      <div class="update-notification-content">
        <p>Nova versão disponível!</p>
        <button id="update-button">Atualizar</button>
        <button id="dismiss-button">Depois</button>
      </div>
    `;
    
    document.body.appendChild(notification);
    
    // Adicionar estilos
    const style = document.createElement('style');
    style.textContent = `
      .update-notification {
        position: fixed;
        bottom: 20px;
        right: 20px;
        background-color: #2c3e50;
        color: white;
        padding: 15px;
        border-radius: 5px;
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.2);
        z-index: 9999;
        animation: slide-in 0.3s ease-out;
      }
      
      @keyframes slide-in {
        from { transform: translateY(100px); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
      }
      
      .update-notification-content {
        display: flex;
        align-items: center;
        gap: 10px;
      }
      
      .update-notification p {
        margin: 0;
      }
      
      .update-notification button {
        border: none;
        padding: 5px 10px;
        border-radius: 3px;
        cursor: pointer;
      }
      
      #update-button {
        background-color: #3498db;
        color: white;
      }
      
      #dismiss-button {
        background-color: transparent;
        color: #ccc;
      }
    `;
    
    document.head.appendChild(style);
    
    // Adicionar eventos
    document.getElementById('update-button').addEventListener('click', () => {
      // Enviar mensagem para o Service Worker atualizar
      navigator.serviceWorker.ready.then(registration => {
        registration.waiting.postMessage({ type: 'SKIP_WAITING' });
      });
      
      // Recarregar a página
      window.location.reload();
    });
    
    document.getElementById('dismiss-button').addEventListener('click', () => {
      document.getElementById('update-notification').remove();
    });
  }
}

// Mostrar notificação offline
function showOfflineNotification() {
  // Criar notificação apenas se ela ainda não existir
  if (!document.getElementById('offline-notification')) {
    const notification = document.createElement('div');
    notification.id = 'offline-notification';
    notification.className = 'offline-notification';
    notification.innerHTML = `
      <div class="offline-notification-content">
        <p>Você está offline. Algumas funcionalidades podem estar limitadas.</p>
        <button id="offline-dismiss-button">OK</button>
      </div>
    `;
    
    document.body.appendChild(notification);
    
    // Adicionar estilos
    const style = document.createElement('style');
    style.textContent = `
      .offline-notification {
        position: fixed;
        top: 20px;
        right: 20px;
        background-color: #e74c3c;
        color: white;
        padding: 15px;
        border-radius: 5px;
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.2);
        z-index: 9999;
        animation: slide-in 0.3s ease-out;
      }
      
      @keyframes slide-in {
        from { transform: translateY(-100px); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
      }
      
      .offline-notification-content {
        display: flex;
        align-items: center;
        gap: 10px;
      }
      
      .offline-notification p {
        margin: 0;
      }
      
      .offline-notification button {
        border: none;
        padding: 5px 10px;
        border-radius: 3px;
        cursor: pointer;
        background-color: transparent;
        color: #fff;
        border: 1px solid #fff;
      }
    `;
    
    document.head.appendChild(style);
    
    // Adicionar eventos
    document.getElementById('offline-dismiss-button').addEventListener('click', () => {
      document.getElementById('offline-notification').remove();
    });
    
    // Auto-remover após 5 segundos
    setTimeout(() => {
      const notification = document.getElementById('offline-notification');
      if (notification) {
        notification.remove();
      }
    }, 5000);
  }
}

// Habilitar fallbacks para modo offline quando Service Worker não estiver disponível
function enableOfflineFallbacks() {
  // Verificar estado da conexão
  window.addEventListener('online', () => {
    document.body.classList.remove('offline-mode');
  });
  
  window.addEventListener('offline', () => {
    document.body.classList.add('offline-mode');
    showOfflineNotification();
  });
  
  // Adicionar classe CSS baseada no estado atual da conexão
  if (!navigator.onLine) {
    document.body.classList.add('offline-mode');
    showOfflineNotification();
  }
  
  // Implementar cache básico usando localStorage
  if (window.localStorage) {
    // Interceptar requisições fetch quando offline
    const originalFetch = window.fetch;
    window.fetch = function(url, options) {
      return originalFetch(url, options)
        .catch(error => {
          if (!navigator.onLine && typeof url === 'string' && !url.includes('/api/')) {
            // Tentar recuperar do cache local
            const cachedResponse = localStorage.getItem('cache_' + url);
            if (cachedResponse) {
              return new Response(new Blob([cachedResponse]), {
                status: 200,
                headers: { 'Content-Type': 'application/json' }
              });
            }
          }
          throw error;
        });
    };
    
    // Armazenar respostas no cache local
    const originalXHROpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function(method, url) {
      const xhr = this;
      const originalOnLoad = xhr.onload;
      
      if (method.toLowerCase() === 'get' && typeof url === 'string' && !url.includes('/api/')) {
        xhr.onload = function() {
          if (xhr.status === 200) {
            try {
              localStorage.setItem('cache_' + url, xhr.responseText);
            } catch (e) {
              console.warn('Erro ao armazenar em cache:', e);
            }
          }
          if (originalOnLoad) {
            originalOnLoad.call(xhr);
          }
        };
      }
      
      return originalXHROpen.apply(this, arguments);
    };
  }
}

// Iniciar o registro do Service Worker
registerServiceWorker();
