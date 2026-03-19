// Service Worker para Dashboards
// Versão: 1.0.0

const CACHE_NAME = 'dashboards-cache-v1';
const OFFLINE_PAGE = '/offline.html';
const ASSETS_TO_CACHE = [
  '/',
  '/offline.html',
  '/static/dist/css/main.min.css',
  '/static/dist/js/main.min.js',
  '/static/dist/js/vendor.min.js',
  '/static/images/logo.png',
  '/static/images/favicon.ico'
];

// Instalação do Service Worker
self.addEventListener('install', event => {
  console.log('[Service Worker] Instalando...');
  
  // Precache dos recursos estáticos
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => {
        console.log('[Service Worker] Pré-cacheando recursos');
        return cache.addAll(ASSETS_TO_CACHE)
          .catch(error => {
            console.error('[Service Worker] Erro ao pré-cachear recursos:', error);
            // Continuar mesmo com falha no cache de alguns recursos
            return Promise.resolve();
          });
      })
      .then(() => {
        console.log('[Service Worker] Instalação concluída');
        return self.skipWaiting();
      })
  );
});

// Ativação do Service Worker
self.addEventListener('activate', event => {
  console.log('[Service Worker] Ativando...');
  
  // Limpar caches antigos
  event.waitUntil(
    caches.keys()
      .then(cacheNames => {
        return Promise.all(
          cacheNames.filter(cacheName => {
            return cacheName !== CACHE_NAME;
          }).map(cacheName => {
            console.log('[Service Worker] Removendo cache antigo:', cacheName);
            return caches.delete(cacheName);
          })
        );
      })
      .then(() => {
        console.log('[Service Worker] Ativação concluída');
        return self.clients.claim();
      })
  );
});

// Estratégia de cache: Network First com fallback para cache
self.addEventListener('fetch', event => {
  // Ignorar requisições não GET ou de outros domínios
  if (event.request.method !== 'GET' || 
      !event.request.url.startsWith(self.location.origin)) {
    return;
  }
  
  // Ignorar requisições para API
  if (event.request.url.includes('/api/')) {
    return;
  }

  // Estratégia Network First para páginas HTML
  if (event.request.headers.get('Accept').includes('text/html')) {
    event.respondWith(
      fetch(event.request)
        .then(response => {
          // Clonar e armazenar em cache a resposta
          const responseClone = response.clone();
          caches.open(CACHE_NAME)
            .then(cache => {
              cache.put(event.request, responseClone);
            });
          return response;
        })
        .catch(() => {
          // Falha na rede, tentar buscar do cache
          return caches.match(event.request)
            .then(cachedResponse => {
              if (cachedResponse) {
                return cachedResponse;
              }
              // Se não estiver no cache, retornar página offline
              return caches.match(OFFLINE_PAGE);
            });
        })
    );
    return;
  }

  // Estratégia Cache First para recursos estáticos
  if (
    event.request.url.match(/\.(css|js|png|jpg|jpeg|gif|svg|ico|woff|woff2|ttf|eot)$/)
  ) {
    event.respondWith(
      caches.match(event.request)
        .then(cachedResponse => {
          if (cachedResponse) {
            // Atualizar o cache em segundo plano
            fetch(event.request)
              .then(response => {
                caches.open(CACHE_NAME)
                  .then(cache => {
                    cache.put(event.request, response.clone());
                  });
              })
              .catch(() => {/* Ignorar erros de rede */});
            
            return cachedResponse;
          }
          
          // Se não estiver no cache, buscar da rede
          return fetch(event.request)
            .then(response => {
              // Clonar e armazenar em cache a resposta
              const responseClone = response.clone();
              caches.open(CACHE_NAME)
                .then(cache => {
                  cache.put(event.request, responseClone);
                });
              return response;
            });
        })
    );
    return;
  }

  // Estratégia Network First para outros recursos
  event.respondWith(
    fetch(event.request)
      .then(response => {
        // Clonar e armazenar em cache a resposta
        const responseClone = response.clone();
        caches.open(CACHE_NAME)
          .then(cache => {
            cache.put(event.request, responseClone);
          });
        return response;
      })
      .catch(() => {
        // Falha na rede, tentar buscar do cache
        return caches.match(event.request);
      })
  );
});

// Lidar com mensagens
self.addEventListener('message', event => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

// Sincronização em segundo plano
self.addEventListener('sync', event => {
  if (event.tag === 'sync-data') {
    event.waitUntil(syncData());
  }
});

// Função para sincronizar dados em segundo plano
async function syncData() {
  try {
    const syncQueue = await getDataFromIndexedDB('syncQueue');
    if (syncQueue && syncQueue.length > 0) {
      // Processar fila de sincronização
      console.log('[Service Worker] Sincronizando dados em segundo plano');
    }
  } catch (error) {
    console.error('[Service Worker] Erro na sincronização:', error);
  }
}

// Função auxiliar para acessar IndexedDB
function getDataFromIndexedDB(storeName) {
  return new Promise((resolve, reject) => {
    try {
      const request = indexedDB.open('dashboards-db', 1);
      
      request.onerror = event => {
        reject('Erro ao abrir IndexedDB');
      };
      
      request.onsuccess = event => {
        const db = event.target.result;
        if (!db.objectStoreNames.contains(storeName)) {
          resolve([]);
          return;
        }
        
        const transaction = db.transaction([storeName], 'readonly');
        const store = transaction.objectStore(storeName);
        const getAllRequest = store.getAll();
        
        getAllRequest.onsuccess = () => {
          resolve(getAllRequest.result);
        };
        
        getAllRequest.onerror = () => {
          reject('Erro ao ler dados do IndexedDB');
        };
      };
      
      request.onupgradeneeded = event => {
        const db = event.target.result;
        if (!db.objectStoreNames.contains(storeName)) {
          db.createObjectStore(storeName, { keyPath: 'id' });
        }
      };
    } catch (error) {
      reject(error);
    }
  });
}