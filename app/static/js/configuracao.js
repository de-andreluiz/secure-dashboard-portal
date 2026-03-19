// Script configuracao.js - versão 1.5 - Produção

// Variáveis globais para o sistema de CSRF Token
var csrfTokenCache = null;
var csrfRequestInProgress = false;
var debugMode = false; // Controle de debug - desativado por padrão
var tokenExpiration = null; // Validade do token em cache
var TOKEN_VALIDITY_MINUTES = 30; // Tempo de validade do token em minutos

// Tentar restaurar o token CSRF do localStorage ao carregar a página
(function() {
    try {
        var savedToken = localStorage.getItem('csrfToken');
        var savedExpiration = localStorage.getItem('csrfTokenExpiration');
        
        if (savedToken && savedExpiration) {
            var expirationTime = parseInt(savedExpiration, 10);
            
            // Verificar se o token ainda é válido (não expirou)
            if (expirationTime > Date.now()) {
                csrfTokenCache = savedToken;
                tokenExpiration = expirationTime;
                debugLog("Token CSRF restaurado do localStorage, válido por mais " + 
                    Math.round((expirationTime - Date.now()) / 60000) + " minutos");
            } else {
                // Token expirado, limpar do localStorage
                localStorage.removeItem('csrfToken');
                localStorage.removeItem('csrfTokenExpiration');
            }
        }
    } catch (e) {
        // Ignorar erros de localStorage (modo privado, etc)
    }
})();

// Função para log condicional - só exibe se o modo debug estiver ativado
function debugLog(message) {
    if (debugMode) {
        console.log(message);
    }
}

// Função para obter o token CSRF de várias fontes possíveis
function getCSRFToken(callback) {
    // Se temos um token em cache e ele não expirou, retorná-lo imediatamente
    if (csrfTokenCache && tokenExpiration && tokenExpiration > Date.now()) {
        debugLog("Usando token CSRF do cache (válido por mais " + 
            Math.round((tokenExpiration - Date.now()) / 60000) + " minutos)");
        if (callback) {
            callback(csrfTokenCache);
            return;
        }
        return csrfTokenCache;
    }
    
    // Se já há uma requisição em andamento, aguardar
    if (csrfRequestInProgress) {
        debugLog("Requisição de token CSRF já em andamento");
        setTimeout(function() {
            getCSRFToken(callback);
        }, 100);
        return '';
    }
    
    // Tentar obter do meta tag
    var tokenMeta = document.querySelector('meta[name="csrf-token"]');
    if (tokenMeta && tokenMeta.getAttribute('content')) {
        saveCSRFToken(tokenMeta.getAttribute('content'));
        debugLog("Token CSRF obtido da meta tag");
        if (callback) {
            callback(csrfTokenCache);
            return;
        }
        return csrfTokenCache;
    }
    
    // Tentar obter de um cookie
    var cookies = document.cookie.split(';');
    for (var i = 0; i < cookies.length; i++) {
        var cookie = cookies[i].trim();
        if (cookie.indexOf('csrf_token=') === 0) {
            saveCSRFToken(cookie.substring('csrf_token='.length, cookie.length));
            debugLog("Token CSRF obtido do cookie");
            if (callback) {
                callback(csrfTokenCache);
                return;
            }
            return csrfTokenCache;
        }
    }
    
    // Tentar obter de um input escondido
    var csrfInput = document.querySelector('input[name="csrf_token"]');
    if (csrfInput && csrfInput.value) {
        saveCSRFToken(csrfInput.value);
        debugLog("Token CSRF obtido do input hidden");
        if (callback) {
            callback(csrfTokenCache);
            return;
        }
        return csrfTokenCache;
    }
    
    // Se não encontrou em nenhuma fonte local, buscar da API (apenas se não tivermos token ou ele expirou)
    if (!csrfTokenCache || !tokenExpiration || tokenExpiration <= Date.now()) {
        csrfRequestInProgress = true;
        debugLog("Buscando token CSRF da API...");
        
        var xhr = new XMLHttpRequest();
        xhr.open('GET', '/api/get-csrf-token', true);
        
        xhr.onload = function() {
            csrfRequestInProgress = false;
            if (this.status === 200) {
                try {
                    var response = JSON.parse(this.responseText);
                    if (response.token) {
                        saveCSRFToken(response.token);
                        debugLog("Token CSRF obtido da API");
                        if (callback) {
                            callback(csrfTokenCache);
                        }
                    } else {
                        console.error("Resposta da API não contém token CSRF");
                        if (callback) {
                            callback('');
                        }
                    }
                } catch (e) {
                    console.error("Erro ao processar resposta da API de token CSRF:", e);
                    if (callback) {
                        callback('');
                    }
                }
            } else {
                console.error("Erro ao buscar token CSRF da API:", this.status);
                if (callback) {
                    callback('');
                }
            }
        };
        
        xhr.onerror = function() {
            csrfRequestInProgress = false;
            console.error("Erro de conexão ao buscar token CSRF");
            if (callback) {
                callback('');
            }
        };
        
        xhr.send();
        return '';
    }
    
    // Se já temos um token (que pode estar expirado), usar como fallback
    if (csrfTokenCache) {
        debugLog("Usando token CSRF do cache (potencialmente expirado)");
        if (callback) {
            callback(csrfTokenCache);
            return;
        }
        return csrfTokenCache;
    }
    
    return '';
}

// Função para salvar o token CSRF com seu tempo de expiração
function saveCSRFToken(token) {
    if (!token) return;
    
    csrfTokenCache = token;
    
    // Definir expiração em X minutos a partir de agora
    tokenExpiration = Date.now() + (TOKEN_VALIDITY_MINUTES * 60 * 1000);
    
    // Tentar salvar no localStorage (se disponível)
    try {
        localStorage.setItem('csrfToken', token);
        localStorage.setItem('csrfTokenExpiration', tokenExpiration.toString());
    } catch (e) {
        // Ignorar erros de localStorage (modo privado, etc)
    }
}

// Função principal para mostrar/ocultar a linha de usuários
function toggleUsuariosDashboard(codigo) {
    console.log('toggleUsuariosDashboard chamado para código:', codigo);
    var row = document.getElementById('usuarios-row-' + codigo);
    if (!row) {
        console.error('Elemento usuarios-row-' + codigo + ' não encontrado');
        return;
    }
    
    if (row.style.display === 'table-row') {
        console.log('Fechando linha de usuários');
        row.style.display = 'none';
    } else {
        console.log('Abrindo linha de usuários');
        // Fechar outros que possam estar abertos
        var allRows = document.querySelectorAll('[id^="usuarios-row-"]');
        for (var i = 0; i < allRows.length; i++) {
            allRows[i].style.display = 'none';
        }
        
        // Abrir o selecionado
        row.style.display = 'table-row';
        
        // Carregar usuários automaticamente
        console.log('Carregando usuários do dashboard', codigo);
        buscarUsuariosDashboard(codigo);
    }
}

// Configuração quando o DOM estiver carregado
document.addEventListener('DOMContentLoaded', function() {
    try {
        // Configurar o interceptor de AJAX para adicionar o token automaticamente
        setupAjaxCSRFHandler();
        
        // Pré-carregar o token CSRF se não estiver no cache ou localStorage
        if (!csrfTokenCache || !tokenExpiration || tokenExpiration <= Date.now()) {
            // Programar para carregar o token após um pequeno delay
            // para não concorrer com outras requisições mais importantes
            setTimeout(function() {
                getCSRFToken(function(token) {
                    debugLog("Token CSRF pré-carregado: " + (token ? "Sucesso" : "Falha"));
                });
            }, 1000);
        }
        
        // Botões "Ver Usuários"
        var botoes = document.querySelectorAll('button[data-toggle-usuarios]');
        
        for (var i = 0; i < botoes.length; i++) {
            (function(botao) {
                botao.onclick = function(e) {
                    e.preventDefault();
                    var codigo = botao.getAttribute('data-toggle-usuarios');
                    toggleUsuariosDashboard(codigo);
                };
            })(botoes[i]);
        }
        
        // Links da barra lateral
        var links = document.querySelectorAll('.sidebar-link');
        
        for (var j = 0; j < links.length; j++) {
            (function(link) {
                link.onclick = function(e) {
                    e.preventDefault();
                    
                    // Atualizar classes ativas
                    for (var k = 0; k < links.length; k++) {
                        links[k].classList.remove('active');
                    }
                    link.classList.add('active');
                    
                    // Mostrar a seção correspondente
                    var targetSection = link.getAttribute('data-section');
                    var sections = document.querySelectorAll('.content-section');
                    
                    for (var l = 0; l < sections.length; l++) {
                        sections[l].style.display = 'none';
                    }
                    
                    var sectionToShow = document.getElementById(targetSection);
                    if (sectionToShow) {
                        sectionToShow.style.display = 'block';
                        
                        // Carregar dados específicos da seção, se necessário
                        if (targetSection === 'dashboard-manage') {
                            carregarDashboardsGerenciamento();
                        }
                    }
                };
            })(links[j]);
        }

        // Botões "Buscar" usuário
        var botoesBuscar = document.querySelectorAll('button[data-buscar-usuario]');

        for (var i = 0; i < botoesBuscar.length; i++) {
            (function(botao) {
                botao.onclick = function(e) {
                    e.preventDefault();
                    var codigo = botao.getAttribute('data-buscar-usuario');
                    buscarUsuariosDashboard(codigo);
                };
            })(botoesBuscar[i]);
        }

        // Botões "Adicionar" usuário
        var botoesAdicionar = document.querySelectorAll('button[data-adicionar-usuario]');

        for (var i = 0; i < botoesAdicionar.length; i++) {
            (function(botao) {
                botao.onclick = function(e) {
                    e.preventDefault();
                    var codigo = botao.getAttribute('data-adicionar-usuario');
                    adicionarUsuarioDashboard(codigo);
                };
            })(botoesAdicionar[i]);
        }
        
        // Aplicar máscara nos campos de CPF
        var camposCpf = document.querySelectorAll('input[id^="add-user-"]');
        for (var i = 0; i < camposCpf.length; i++) {
            (function(campo) {
                campo.addEventListener('input', function(e) {
                    var value = e.target.value.replace(/\D/g, '');
                    
                    // Limitar a 11 caracteres
                    if (value.length > 11) {
                        value = value.slice(0, 11);
                    }
                    
                    // Aplicar formatação CPF: 000.000.000-00
                    if (value.length > 9) {
                        e.target.value = value.replace(/(\d{3})(\d{3})(\d{3})(\d{1,2})/, '$1.$2.$3-$4');
                    } else if (value.length > 6) {
                        e.target.value = value.replace(/(\d{3})(\d{3})(\d{1,3})/, '$1.$2.$3');
                    } else if (value.length > 3) {
                        e.target.value = value.replace(/(\d{3})(\d{1,3})/, '$1.$2');
                    } else {
                        e.target.value = value;
                    }
                });
                
                // Impedir colar conteúdo que exceda 11 dígitos
                campo.addEventListener('paste', function(e) {
                    // Aguardar pelo conteúdo colado
                    setTimeout(function() {
                        var value = campo.value.replace(/\D/g, '');
                        if (value.length > 11) {
                            value = value.slice(0, 11);
                            campo.value = value.replace(/(\d{3})(\d{3})(\d{3})(\d{1,2})/, '$1.$2.$3-$4');
                        }
                    }, 0);
                });
            })(camposCpf[i]);
        }

        // Botão Adicionar Dashboard
        var btnAddDashboard = document.getElementById('btn-add-dashboard');
        if (btnAddDashboard) {
            btnAddDashboard.onclick = function(e) {
                e.preventDefault();
                abrirModalDashboard('add', null);
            };
        }

        // Configuração do formulário de dashboard
        var dashboardForm = document.getElementById('dashboard-form');
        if (dashboardForm) {
            dashboardForm.onsubmit = function(e) {
                e.preventDefault();
                salvarDashboard();
            };
        }
    } catch (error) {
        // Silenciando erros em produção
    }
});

function buscarUsuariosDashboard(codigo) {
    var tbody = document.getElementById('usuarios-tbody-' + codigo);
    var searchInput = document.getElementById('search-users-' + codigo);
    
    if (!tbody || !searchInput) {
        return;
    }
    
    // Mostrar indicador de carregamento
    tbody.innerHTML = `
        <tr>
            <td colspan="3" class="text-center">
                <p class="text-lg font-light">
                    <span class="material-icons" style="font-size: 2rem; color: #6b7280;">hourglass_empty</span>
                    <br>Buscando usuários...
                </p>
            </td>
        </tr>
    `;

    // Buscar usuários via AJAX - esta chamada retorna dados reais do banco de dados
    var xhr = new XMLHttpRequest();
    var url = '/api/dashboard/' + codigo + '/usuarios';
    
    // Adicionar parâmetro de busca se houver texto no campo
    var termoBusca = searchInput.value.trim();
    if (termoBusca) {
        url += '?q=' + encodeURIComponent(termoBusca);
    }
    
    // Obter o token CSRF
    var csrfToken = '';
    var csrfInput = document.querySelector('.dashboard-csrf-token');
    if (csrfInput) {
        csrfToken = csrfInput.value;
    }
    
    xhr.open('GET', url, true);
    xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
    if (csrfToken) {
        xhr.setRequestHeader('X-CSRFToken', csrfToken);
    }
    
    xhr.onload = function() {
        if (this.status == 200) {
            try {
                var usuarios = JSON.parse(this.responseText);
                
                if (usuarios && usuarios.length > 0) {
                    var usuariosHTML = '';
                    
                    for (var i = 0; i < usuarios.length; i++) {
                        usuariosHTML += `
                            <tr>
                                                <td>${formatarCPF(usuarios[i].CPF)}</td>
                                                <td>${usuarios[i].NOME}</td>
                                                <td>
                                                    <button type="button" class="btn btn-sm bg-red-600" 
                                                        data-remover-usuario="${usuarios[i].CPF}" 
                                                        data-dashboard="${codigo}"
                                                        onclick="removerUsuarioDashboard('${usuarios[i].CPF}', '${codigo}')">
                                                        <span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">remove</span>
                                                        Remover Acesso
                                                    </button>
                                                </td>
                            </tr>
                        `;
                    }
                    
                    tbody.innerHTML = usuariosHTML;
                    
                    // Os botões de remover já têm o evento onclick definido no HTML gerado
                } else {
                    // Exibir mensagem de nenhum usuário encontrado
                    tbody.innerHTML = `
                        <tr>
                            <td colspan="3" class="text-center">
                                <p class="text-lg font-light">
                                    <span class="material-icons" style="font-size: 2rem; color: #6b7280;">info</span>
                                    <br>Nenhum usuário encontrado para este dashboard.
                                </p>
                            </td>
                        </tr>
                    `;
                }
            } catch (e) {
                console.error("Erro ao processar resposta JSON:", e);
                // Erro ao processar resposta JSON
                tbody.innerHTML = `
                    <tr>
                        <td colspan="3" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao processar dados. Tente novamente.
                            </p>
                        </td>
                    </tr>
                `;
            }
        } else if (this.status == 403) {
            // Erro de permissão
            tbody.innerHTML = `
                <tr>
                    <td colspan="3" class="text-center">
                        <p class="text-lg font-light">
                            <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">no_accounts</span>
                            <br>Você não tem permissão para visualizar os usuários deste dashboard.
                        </p>
                    </td>
                </tr>
            `;
        } else {
            // Outro erro na chamada AJAX
            try {
                var errorData = JSON.parse(this.responseText);
                var errorMsg = errorData.error || errorData.details || "Erro desconhecido";
                
                tbody.innerHTML = `
                    <tr>
                        <td colspan="3" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao buscar usuários: ${errorMsg}
                            </p>
                            <small class="text-gray-500">Status: ${this.status}</small>
                        </td>
                    </tr>
                `;
            } catch (e) {
                tbody.innerHTML = `
                    <tr>
                        <td colspan="3" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao buscar usuários. Tente novamente.
                            </p>
                            <small class="text-gray-500">Status: ${this.status}</small>
                        </td>
                    </tr>
                `;
            }
        }
    };
    
    xhr.onerror = function() {
        // Erro de conexão
        tbody.innerHTML = `
            <tr>
                <td colspan="3" class="text-center">
                    <p class="text-lg font-light">
                        <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                        <br>Erro de conexão ao buscar usuários.
                    </p>
                </td>
            </tr>
        `;
    };
    
    xhr.send();
}

// Função auxiliar para formatar CPF
function formatarCPF(cpf) {
    if (!cpf) return '';
    
    // Remover caracteres não numéricos
    cpf = cpf.replace(/\D/g, '');
    
    // Verificar se tem 11 dígitos
    if (cpf.length !== 11) return cpf;
    
    // Formatar como 000.000.000-00
    return cpf.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, '$1.$2.$3-$4');
}

// Função para atualizar os contadores dos dashboards
// Função mantida como vazia para não quebrar chamadas existentes
function atualizarContadoresDashboard() {
    // Função removida mas mantida como vazia para compatibilidade
}

// Função para atualizar contadores de usuários
// Função mantida como vazia para não quebrar chamadas existentes
function atualizarContadoresUsuarios() {
    // Função removida mas mantida como vazia para compatibilidade
}

function adicionarUsuarioDashboard(codigo) {
    var inputCpf = document.getElementById('add-user-' + codigo);
    var messageDiv = document.getElementById('add-user-message-' + codigo);
    
    if (!inputCpf || !messageDiv) {
        return;
    }
    
    var cpf = inputCpf.value.trim();
    
    // Remover caracteres não numéricos para verificação
    var cpfNumerico = cpf.replace(/\D/g, '');
    
    // Verificar se o CPF tem exatamente 11 dígitos
    if (!cpf) {
        messageDiv.innerHTML = '<div class="alert alert-danger">Por favor, informe um CPF válido.</div>';
        return;
    } else if (cpfNumerico.length !== 11) {
        messageDiv.innerHTML = '<div class="alert alert-danger">O CPF deve conter exatamente 11 dígitos numéricos.</div>';
        return;
    }
    
    // Desabilitar o botão e mostrar loading
    var botao = document.querySelector(`button[data-adicionar-usuario="${codigo}"]`);
    if (botao) {
        botao.disabled = true;
        botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem;">hourglass_empty</span> Adicionando...`;
    }
    
    // Obter o token CSRF
    var csrfToken = '';
    var csrfInput = document.querySelector('.dashboard-csrf-token');
    if (csrfInput) {
        csrfToken = csrfInput.value;
    }
    
    // Preparar dados para envio
    var dados = {cpf: cpfNumerico, csrf_token: csrfToken}; // Usa o CPF apenas com números e adiciona o token CSRF
    
    // Fazer solicitação para adicionar o usuário via AJAX
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/dashboard/' + codigo + '/adicionar-usuario', true);
    xhr.setRequestHeader('Content-Type', 'application/json;charset=UTF-8');
    xhr.setRequestHeader('X-CSRFToken', csrfToken);
    xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
    
    xhr.onload = function() {
        if (this.status == 200) {
            try {
                var response = JSON.parse(this.responseText);
                if (response.success) {
                    // Sucesso - limpar campo
                    messageDiv.innerHTML = '<div class="alert alert-success">Usuário adicionado com sucesso!</div>';
                    inputCpf.value = '';
                    
                    // Recarregar lista de usuários
                    buscarUsuariosDashboard(codigo);
                    
                    // Atualizar contador na tabela principal
                    var dashboardRow = document.querySelector(`button[data-toggle-usuarios="${codigo}"]`).closest('tr');
                    if (dashboardRow && dashboardRow.cells[1]) {
                        var usuariosAtual = parseInt(dashboardRow.cells[1].textContent) || 0;
                        dashboardRow.cells[1].textContent = usuariosAtual + 1;
                        dashboardRow.cells[1].classList.add('highlight-change');
                        setTimeout(function() {
                            dashboardRow.cells[1].classList.remove('highlight-change');
                        }, 1500);
                    }
                    
                    // Atualizar todos os contadores para garantir valores corretos
                    setTimeout(function() {
                        atualizarContadoresDashboard();
                    }, 500);
                } else {
                    messageDiv.innerHTML = '<div class="alert alert-danger">Erro: ' + (response.error || "Falha ao adicionar usuário") + '</div>';
                }
            } catch (e) {
                console.error('Erro ao processar resposta:', e);
                messageDiv.innerHTML = '<div class="alert alert-danger">Erro ao processar resposta do servidor</div>';
            }
        } else if (this.status == 404) {
            messageDiv.innerHTML = '<div class="alert alert-danger">Usuário não encontrado</div>';
        } else if (this.status == 409) {
            messageDiv.innerHTML = '<div class="alert alert-info">Este usuário já tem acesso a este dashboard</div>';
        } else if (this.status == 403) {
            messageDiv.innerHTML = '<div class="alert alert-danger">Acesso negado. Recarregue a página e tente novamente.</div>';
        } else {
            messageDiv.innerHTML = '<div class="alert alert-danger">Erro ao adicionar usuário. Status: ' + this.status + '</div>';
        }
        
        // Reativar o botão
        if (botao) {
            botao.disabled = false;
            botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">add</span> Adicionar`;
        }
    };
    
    xhr.onerror = function() {
        messageDiv.innerHTML = '<div class="alert alert-danger">Erro de conexão ao adicionar usuário</div>';
        if (botao) {
            botao.disabled = false;
            botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">add</span> Adicionar`;
        }
    };
    
    xhr.send(JSON.stringify(dados));
}

function removerUsuarioDashboard(cpf, codigo) {
    if (confirm("Deseja realmente remover o acesso deste usuário?")) {
        // Mostrar loading no botão ou na área
        var botao = document.querySelector(`button[data-remover-usuario="${cpf}"][data-dashboard="${codigo}"]`);
        if (botao) {
            botao.disabled = true;
            botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem;">hourglass_empty</span> Removendo...`;
        }
        
        // Obter o token CSRF
        var csrfToken = '';
        var csrfInput = document.querySelector('.dashboard-csrf-token');
        if (csrfInput) {
            csrfToken = csrfInput.value;
        }
        
        // Preparar dados para envio
        var dados = {cpf: cpf, csrf_token: csrfToken};
        
        // Fazer solicitação para remover o usuário via AJAX
        var xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/dashboard/' + codigo + '/remover-usuario', true);
        xhr.setRequestHeader('Content-Type', 'application/json;charset=UTF-8');
        xhr.setRequestHeader('X-CSRFToken', csrfToken);
        xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
        
        xhr.onload = function() {
            if (this.status == 200) {
                try {
                    var response = JSON.parse(this.responseText);
                    if (response.success) {
                        // Sucesso - recarregar lista de usuários
                        buscarUsuariosDashboard(codigo);
                        
                        // Atualizar contador na tabela principal
                        var dashboardRow = document.querySelector(`button[data-toggle-usuarios="${codigo}"]`).closest('tr');
                        if (dashboardRow && dashboardRow.cells[1]) {
                            var usuariosAtual = parseInt(dashboardRow.cells[1].textContent) || 0;
                            if (usuariosAtual > 0) {
                                dashboardRow.cells[1].textContent = usuariosAtual - 1;
                                dashboardRow.cells[1].classList.add('highlight-change');
                                setTimeout(function() {
                                    dashboardRow.cells[1].classList.remove('highlight-change');
                                }, 1500);
                            }
                        }
                        
                        // Atualizar todos os contadores para garantir valores corretos
                        setTimeout(function() {
                            atualizarContadoresDashboard();
                        }, 500);
                    } else {
                        mostrarNotificacao("Erro: " + (response.error || "Falha ao remover usuário"), "error");
                        if (botao) {
                            botao.disabled = false;
                            botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">remove</span> Remover Acesso`;
                        }
                    }
                } catch (e) {
                    mostrarNotificacao("Erro ao processar resposta do servidor", "error");
                    if (botao) {
                        botao.disabled = false;
                        botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">remove</span> Remover Acesso`;
                    }
                }
            } else {
                mostrarNotificacao("Erro ao remover usuário. Status: " + this.status, "error");
                if (botao) {
                    botao.disabled = false;
                    botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">remove</span> Remover Acesso`;
                }
            }
        };
        
        xhr.onerror = function() {
            mostrarNotificacao("Erro de conexão ao remover usuário", "error");
            if (botao) {
                botao.disabled = false;
                botao.innerHTML = `<span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">remove</span> Remover Acesso`;
            }
        };
        
        xhr.send(JSON.stringify(dados));
    }
}

function abrirModalDashboard(tipo, codigo) {
    var modal = document.getElementById('dashboard-modal');
    if (!modal) {
        console.error("Elemento 'dashboard-modal' não encontrado");
        return;
    }
    
    // Limpar mensagens anteriores
    var messageDiv = document.getElementById('dashboard-form-message');
    if (messageDiv) {
        messageDiv.innerHTML = '';
    }
    
    // Reinicializar o botão de salvar
    var btnSalvar = document.querySelector('#dashboard-form button[type="submit"]');
    if (btnSalvar) {
        btnSalvar.disabled = false;
        btnSalvar.innerHTML = 'Salvar Dashboard';
    }
    
    // Definir o título do modal de acordo com o tipo
    var modalTitle = document.getElementById('dashboard-modal-title');
    if (modalTitle) {
        modalTitle.textContent = tipo === 'edit' ? 'Editar Dashboard' : 'Adicionar novo dashboard';
    }
    
    // Configurar o formulário para indicar se é adição ou edição
    var formAction = document.getElementById('dashboard-form-action');
    if (formAction) {
        formAction.value = tipo;
    }
    
    // Limpar campos do formulário
    var codigoInput = document.getElementById('dashboard-codigo');
    var nomeInput = document.getElementById('dashboard-nome');
    var urlInput = document.getElementById('dashboard-url');
    var ativoSelect = document.getElementById('dashboard-ativo');
    var codigoOriginal = document.getElementById('dashboard-form-codigo-original');
    
    if (nomeInput) nomeInput.value = '';
    if (urlInput) urlInput.value = '';
    if (ativoSelect) ativoSelect.value = '1';
    if (codigoInput) codigoInput.value = '';
    if (codigoOriginal) codigoOriginal.value = '';
    
    // Se for edição, carregar os dados do dashboard
    if (tipo === 'edit' && codigo) {
        // Mostrar loading no formulário
        if (messageDiv) {
            messageDiv.innerHTML = `
                <div class="text-center p-4">
                    <span class="material-icons rotate" style="font-size: 3rem; color: #6b7280;">sync</span>
                    <p class="mt-2">Carregando dados do dashboard...</p>
                </div>
            `;
        }
        
        // Buscar dados do dashboard via API
        var xhr = new XMLHttpRequest();
        xhr.open('GET', '/api/dashboard/' + codigo, true);
        
        xhr.onload = function() {
            if (this.status === 200) {
                try {
                    var dashboard = JSON.parse(this.responseText);
                    
                    // Limpar mensagem de loading
                    if (messageDiv) {
                        messageDiv.innerHTML = '';
                    }
                    
                    // Preencher os campos com os dados do dashboard
                    if (codigoInput) codigoInput.value = dashboard.codigo || '';
                    if (nomeInput) nomeInput.value = dashboard.nome || '';
                    if (urlInput) urlInput.value = dashboard.url || '';
                    if (ativoSelect) ativoSelect.value = dashboard.ativo ? '1' : '0';
                    if (codigoOriginal) codigoOriginal.value = dashboard.codigo || '';
                    
                } catch (e) {
                    console.error('Erro ao processar dados do dashboard:', e);
                    mostrarNotificacao('Erro ao carregar dados do dashboard', 'error');
                    
                    if (messageDiv) {
                        messageDiv.innerHTML = '<div class="alert alert-danger">Erro ao carregar dados do dashboard</div>';
                    }
                }
            } else {
                mostrarNotificacao('Erro ao carregar dados do dashboard', 'error');
                if (messageDiv) {
                    messageDiv.innerHTML = '<div class="alert alert-danger">Erro ao carregar dados do dashboard</div>';
                }
            }
        };
        
        xhr.onerror = function() {
            mostrarNotificacao('Erro de conexão ao buscar dados do dashboard', 'error');
            if (messageDiv) {
                messageDiv.innerHTML = '<div class="alert alert-danger">Erro de conexão ao buscar dados do dashboard</div>';
            }
        };
        
        xhr.send();
    }
    
    // Exibir o modal
    modal.style.display = 'block';
    
    // Configurar o botão X para fechar o modal
    var closeBtn = document.getElementById('close-dashboard-modal');
    if (closeBtn) {
        closeBtn.onclick = function() {
            fecharModalDashboard();
        };
    }
    
    // Configurar o botão de cancelar
    var btnCancelar = document.getElementById('btn-cancelar-dashboard');
    if (btnCancelar) {
        btnCancelar.onclick = function() {
            fecharModalDashboard();
        };
    }
    
    // Fechar modal ao clicar fora dele
    window.onclick = function(event) {
        if (event.target == modal) {
            fecharModalDashboard();
        }
    };
    
    // Configurar o formulário para salvar
    var form = document.getElementById('dashboard-form');
    if (form) {
        form.onsubmit = function(e) {
            e.preventDefault();
            salvarDashboard();
        };
    }
}

// Função para fechar o modal
function fecharModalDashboard() {
    var modal = document.getElementById('dashboard-modal');
    if (modal) {
        modal.style.display = 'none';
        
        // Reinicializar o botão de salvar
        var btnSalvar = document.querySelector('#dashboard-form button[type="submit"]');
        if (btnSalvar) {
            btnSalvar.disabled = false;
            btnSalvar.innerHTML = 'Salvar Dashboard';
        }
        
        // Limpar mensagens
        var messageDiv = document.getElementById('dashboard-form-message');
        if (messageDiv) {
            messageDiv.innerHTML = '';
        }
    }
}

function salvarDashboard() {
    var messageDiv = document.getElementById('dashboard-form-message');
    
    // Obter valores do formulário
    var nome = document.getElementById('dashboard-nome').value.trim();
    var url = document.getElementById('dashboard-url').value.trim();
    var ativo = document.getElementById('dashboard-ativo').value === '1';
    var codigo = document.getElementById('dashboard-form-codigo-original').value;
    var tipoAcao = document.getElementById('dashboard-form-action').value;
    
    debugLog("Preparando para salvar dashboard: " + JSON.stringify({
        nome: nome,
        url: url,
        ativo: ativo,
        codigo: codigo,
        tipoAcao: tipoAcao
    }));
    
    // Validar campos
    if (!nome) {
        if (messageDiv) {
            messageDiv.innerHTML = '<div class="alert alert-danger">Por favor, preencha o nome do dashboard</div>';
        }
        return;
    }
    
    // Desabilitar o botão de salvar
    var btnSalvar = document.querySelector('#dashboard-form button[type="submit"]');
    if (btnSalvar) {
        btnSalvar.disabled = true;
        btnSalvar.innerHTML = '<span class="material-icons rotate">sync</span> Salvando...';
    }
    
    // Preparar dados
    var dados = {
        nome: nome,
        url: url,
        ativo: ativo
    };
    
    // Se tem código, é uma edição
    var isUpdate = tipoAcao === 'edit' && codigo;
    if (isUpdate) {
        dados.codigo = codigo;
    }
    
    var endpoint = isUpdate ? '/api/dashboard/atualizar' : '/api/dashboard/criar';
    debugLog(`Enviando requisição para ${endpoint} com dados: ${JSON.stringify(dados)}`);
    
    // Fazer a requisição para salvar
    var xhr = new XMLHttpRequest();
    xhr.open('POST', endpoint, true);
    xhr.setRequestHeader('Content-Type', 'application/json');
    
    // Adicionar token CSRF no cabeçalho
    getCSRFToken(function(token) {
        xhr.setRequestHeader('X-CSRFToken', token);
        xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest'); // Adicionar indicador AJAX
        
        xhr.onload = function() {
            debugLog(`Resposta do servidor (${this.status}): ${this.responseText}`);
            
            if (this.status === 200) {
                try {
                    var response = JSON.parse(this.responseText);
                    
                    if (response.success) {
                        if (messageDiv) {
                            messageDiv.innerHTML = '<div class="alert alert-success">Dashboard salvo com sucesso!</div>';
                        }
                        
                        mostrarNotificacao(
                            isUpdate ? 'Dashboard atualizado com sucesso!' : 'Novo dashboard criado com sucesso!',
                            'success'
                        );
                        
                        // Atualizar a tabela sem recarregar a página
                        if (isUpdate) {
                            // Se for uma atualização, atualizar apenas a linha específica
                            atualizarLinhaDashboard(codigo, {
                                nome: nome,
                                url: url,
                                ativo: ativo
                            });
                        } else {
                            // Se for uma criação, recarregar toda a tabela
                            carregarDashboardsGerenciamento();
                        }
                        
                        // Fechar o modal após um breve atraso
                        setTimeout(function() {
                            // Garantir que o botão seja reabilitado antes de fechar o modal
                            if (btnSalvar) {
                                btnSalvar.disabled = false;
                                btnSalvar.innerHTML = 'Salvar Dashboard';
                            }
                            fecharModalDashboard();
                        }, 1000);
                    } else {
                        console.error("Erro retornado pelo servidor:", response.error);
                        if (messageDiv) {
                            messageDiv.innerHTML = `<div class="alert alert-danger">Erro: ${response.error || 'Falha ao salvar dashboard'}</div>`;
                        }
                        if (btnSalvar) {
                            btnSalvar.disabled = false;
                            btnSalvar.innerHTML = 'Salvar Dashboard';
                        }
                    }
                } catch (e) {
                    console.error('Erro ao processar resposta:', e, "Resposta original:", this.responseText);
                    if (messageDiv) {
                        messageDiv.innerHTML = '<div class="alert alert-danger">Erro ao processar resposta do servidor</div>';
                    }
                    if (btnSalvar) {
                        btnSalvar.disabled = false;
                        btnSalvar.innerHTML = 'Salvar Dashboard';
                    }
                }
            } else {
                try {
                    var errorResponse = JSON.parse(this.responseText);
                    console.error(`Erro ${this.status}:`, errorResponse);
                    if (messageDiv) {
                        messageDiv.innerHTML = `<div class="alert alert-danger">Erro: ${errorResponse.error || `Status ${this.status}`}</div>`;
                        if (errorResponse.details) {
                            messageDiv.innerHTML += `<div class="mt-2 text-sm text-red-700">${errorResponse.details}</div>`;
                        }
                    }
                } catch (e) {
                    console.error(`Erro ${this.status} (não foi possível analisar resposta):`, this.responseText);
                    if (messageDiv) {
                        messageDiv.innerHTML = `<div class="alert alert-danger">Erro ao salvar dashboard (Status: ${this.status})</div>`;
                    }
                }
                
                if (btnSalvar) {
                    btnSalvar.disabled = false;
                    btnSalvar.innerHTML = 'Salvar Dashboard';
                }
            }
        };
        
        xhr.onerror = function() {
            console.error("Erro de conexão:", xhr.status, xhr.statusText);
            if (messageDiv) {
                messageDiv.innerHTML = '<div class="alert alert-danger">Erro de conexão ao salvar dashboard</div>';
            }
            if (btnSalvar) {
                btnSalvar.disabled = false;
                btnSalvar.innerHTML = 'Salvar Dashboard';
            }
        };
        
        // Enviar dados com o token CSRF
        xhr.send(JSON.stringify(dados));
    });
}

// Função para atualizar apenas uma linha específica na tabela de dashboards
function atualizarLinhaDashboard(codigo, dashboardAtualizado) {
    var tbody = document.getElementById('dashboards-manage-table');
    if (!tbody) {
        debugLog("Elemento dashboards-manage-table não encontrado");
        return false;
    }
    
    // Encontrar a linha do dashboard pelo código nos botões de editar
    var botaoEditar = tbody.querySelector(`button[data-editar-dashboard="${codigo}"]`);
    if (!botaoEditar) {
        debugLog(`Botão de editar para o dashboard ${codigo} não encontrado, recarregando tabela completa`);
        carregarDashboardsGerenciamento();
        return false;
    }
    
    // Obter a linha (tr) que contém o botão
    var linhaDashboard = botaoEditar.closest('tr');
    if (!linhaDashboard) {
        debugLog(`Linha para o dashboard ${codigo} não encontrada, recarregando tabela completa`);
        carregarDashboardsGerenciamento();
        return false;
    }
    
    // Atualizar os dados da linha com as informações atualizadas
    var colunas = linhaDashboard.querySelectorAll('td');
    if (colunas.length >= 4) {
        // Coluna do nome
        colunas[0].textContent = dashboardAtualizado.nome || "";
        
        // Coluna do status
        colunas[1].innerHTML = dashboardAtualizado.ativo 
            ? '<span class="badge badge-success">Ativo</span>' 
            : '<span class="badge badge-danger">Inativo</span>';
        
        // Coluna da URL
        colunas[2].textContent = dashboardAtualizado.url || "-";
        colunas[2].className = "truncate"; // Garantir que a classe seja mantida
        
        // Adicionar classe de destaque para indicar mudança
        linhaDashboard.classList.add('highlight-change');
        
        // Remover a classe após a animação
        setTimeout(function() {
            linhaDashboard.classList.remove('highlight-change');
        }, 2000);
        
        debugLog(`Linha do dashboard ${codigo} atualizada com sucesso`);
        return true;
    } else {
        debugLog(`Estrutura da linha para o dashboard ${codigo} não é a esperada, recarregando tabela completa`);
        carregarDashboardsGerenciamento();
        return false;
    }
}

// Função para carregar todos os dashboards na tabela de gerenciamento
function carregarDashboardsGerenciamento() {
    var tbody = document.getElementById('dashboards-manage-table');
    if (!tbody) {
        console.error("Elemento dashboards-manage-table não encontrado");
        return;
    }
    
    
    // Fazer solicitação para buscar todos os dashboards
    var xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/dashboards/listar', true);
    
    xhr.onload = function() {
        if (this.status === 200) {
            try {
                var dashboards = JSON.parse(this.responseText);
                
                if (dashboards && dashboards.length > 0) {
                    var dashboardsHTML = '';
                    
                    for (var i = 0; i < dashboards.length; i++) {
                        var dashboard = dashboards[i];
                        
                        dashboardsHTML += `
                            <tr>
                                <td>${dashboard.nome || ""}</td>
                                <td>
                                    ${dashboard.ativo 
                                        ? '<span class="badge badge-success">Ativo</span>' 
                                        : '<span class="badge badge-danger">Inativo</span>'}
                                </td>
                                <td class="truncate">${dashboard.url || "-"}</td>
                                <td>${dashboard.usuarios || 0}</td>
                                <td>
                                    <button type="button" class="btn btn-sm bg-blue-600" data-editar-dashboard="${dashboard.codigo}">
                                        <span class="material-icons" style="font-size: 1.25rem; margin-right: 0.25rem;">edit</span>
                                        Editar
                                    </button>
                                </td>
                            </tr>
                        `;
                    }
                    
                    tbody.innerHTML = dashboardsHTML;
                    debugLog("HTML da tabela gerado com sucesso");
                    
                    // Adicionar listeners nos botões de editar
                    var botoesEditar = tbody.querySelectorAll('[data-editar-dashboard]');
                    for (var j = 0; j < botoesEditar.length; j++) {
                        botoesEditar[j].addEventListener('click', function(e) {
                            e.preventDefault();
                            var codigo = this.getAttribute('data-editar-dashboard');
                            abrirModalDashboard('edit', codigo);
                        });
                    }
                } else {
                    debugLog("Nenhum dashboard encontrado");
                    tbody.innerHTML = `
                        <tr>
                            <td colspan="5" class="text-center">
                                <p class="text-lg font-light">
                                    <span class="material-icons" style="font-size: 2rem; color: #6b7280;">info</span>
                                    <br>Não há dashboards cadastrados.
                                </p>
                            </td>
                        </tr>
                    `;
                }
            } catch (e) {
                console.error("Erro ao processar resposta JSON:", e, "Resposta:", this.responseText);
                tbody.innerHTML = `
                    <tr>
                        <td colspan="5" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao processar dados: ${e.message || 'Erro desconhecido'}
                            </p>
                            <p class="text-sm text-gray-500 mt-2">Verifique o console para mais detalhes.</p>
                        </td>
                    </tr>
                `;
            }
        } else if (this.status === 403) {
            debugLog("Acesso negado à API de dashboards");
            tbody.innerHTML = `
                <tr>
                    <td colspan="5" class="text-center">
                        <p class="text-lg font-light">
                            <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">no_accounts</span>
                            <br>Você não tem permissão para gerenciar dashboards.
                        </p>
                    </td>
                </tr>
            `;
        } else {
            try {
                var errorResponse = JSON.parse(this.responseText);
                var errorMsg = errorResponse.error || errorResponse.details || "Erro desconhecido";
                console.error("Erro HTTP " + this.status + ":", errorMsg);
                
                tbody.innerHTML = `
                    <tr>
                        <td colspan="5" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao buscar dashboards: ${errorMsg}
                            </p>
                            <p class="text-sm text-gray-500">Status: ${this.status}</p>
                        </td>
                    </tr>
                `;
            } catch (e) {
                console.error("Erro HTTP " + this.status + ", não foi possível processar detalhes");
                tbody.innerHTML = `
                    <tr>
                        <td colspan="5" class="text-center">
                            <p class="text-lg font-light">
                                <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                                <br>Erro ao buscar dashboards (Status HTTP: ${this.status})
                            </p>
                            <p class="text-sm text-gray-500 mt-2">Tente atualizar a página.</p>
                        </td>
                    </tr>
                `;
            }
        }
    };
    
    xhr.onerror = function() {
        console.error("Erro de conexão ao chamar a API dashboards/listar");
        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center">
                    <p class="text-lg font-light">
                        <span class="material-icons" style="font-size: 2rem; color: #b91c1c;">error</span>
                        <br>Erro de conexão ao buscar dashboards.
                    </p>
                    <p class="text-sm text-gray-500 mt-2">Verifique sua conexão e tente novamente.</p>
                </td>
            </tr>
        `;
    };
    
    xhr.send();
}

// Função para mostrar notificações
function mostrarNotificacao(mensagem, tipo = 'info') {
    // Criar o elemento de notificação
    var notificacao = document.createElement('div');
    notificacao.className = 'notificacao notificacao-' + tipo;
    
    // Ícone baseado no tipo
    var icone = '';
    switch (tipo) {
        case 'success':
            icone = '<span class="material-icons">check_circle</span>';
            break;
        case 'error':
            icone = '<span class="material-icons">error</span>';
            break;
        case 'warning':
            icone = '<span class="material-icons">warning</span>';
            break;
        default:
            icone = '<span class="material-icons">info</span>';
    }
    
    // Conteúdo da notificação
    notificacao.innerHTML = `
        <div class="notificacao-conteudo">
            ${icone}
            <div class="notificacao-mensagem">${mensagem}</div>
            <button class="notificacao-fechar">
                <span class="material-icons">close</span>
            </button>
        </div>
    `;
    
    // Verificar se o container de notificações existe, senão criá-lo
    var container = document.getElementById('notificacoes-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'notificacoes-container';
        document.body.appendChild(container);
        
        // Adicionar estilos CSS para o container
        var style = document.createElement('style');
        style.textContent = `
            #notificacoes-container {
                position: fixed;
                top: 20px;
                right: 20px;
                z-index: 9999;
                display: flex;
                flex-direction: column;
                gap: 10px;
                max-width: 350px;
            }
            .notificacao {
                background-color: white;
                border-radius: 4px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.2);
                overflow: hidden;
                animation: slide-in 0.3s ease-out;
                transform-origin: top right;
            }
            .notificacao-conteudo {
                display: flex;
                align-items: center;
                padding: 12px 16px;
            }
            .notificacao-info {
                border-left: 4px solid #3b82f6;
            }
            .notificacao-success {
                border-left: 4px solid #10b981;
            }
            .notificacao-error {
                border-left: 4px solid #ef4444;
            }
            .notificacao-warning {
                border-left: 4px solid #f59e0b;
            }
            .notificacao .material-icons {
                margin-right: 12px;
                font-size: 24px;
            }
            .notificacao-info .material-icons {
                color: #3b82f6;
            }
            .notificacao-success .material-icons {
                color: #10b981;
            }
            .notificacao-error .material-icons {
                color: #ef4444;
            }
            .notificacao-warning .material-icons {
                color: #f59e0b;
            }
            .notificacao-mensagem {
                flex: 1;
                margin-right: 12px;
            }
            .notificacao-fechar {
                background: transparent;
                border: none;
                cursor: pointer;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 0;
            }
            .notificacao-fechar .material-icons {
                font-size: 18px;
                color: #6b7280;
                margin-right: 0;
            }
            @keyframes slide-in {
                from {
                    transform: translateX(100%);
                    opacity: 0;
                }
                to {
                    transform: translateX(0);
                    opacity: 1;
                }
            }
            @keyframes slide-out {
                from {
                    transform: translateX(0);
                    opacity: 1;
                }
                to {
                    transform: translateX(100%);
                    opacity: 0;
                }
            }
            .notificacao.saindo {
                animation: slide-out 0.3s ease-in forwards;
            }
            /* Classe para rotação do ícone de carregamento */
            .rotate {
                animation: spin 1s linear infinite;
            }
            @keyframes spin {
                from {
                    transform: rotate(0deg);
                }
                to {
                    transform: rotate(360deg);
                }
            }
            /* Estilos para alertas dentro do modal */
            .alert {
                padding: 12px 16px;
                margin-bottom: 16px;
                border-radius: 4px;
                font-size: 14px;
            }
            .alert-success {
                background-color: #d1fae5;
                color: #065f46;
                border-left: 4px solid #10b981;
            }
            .alert-danger {
                background-color: #fee2e2;
                color: #b91c1c;
                border-left: 4px solid #ef4444;
            }
            .alert-info {
                background-color: #dbeafe;
                color: #1e40af;
                border-left: 4px solid #3b82f6;
            }
            .alert-warning {
                background-color: #fef3c7;
                color: #92400e;
                border-left: 4px solid #f59e0b;
            }
        `;
        document.head.appendChild(style);
    }
    
    // Adicionar notificação ao container
    container.appendChild(notificacao);
    
    // Adicionar evento de fechar
    var botaoFechar = notificacao.querySelector('.notificacao-fechar');
    botaoFechar.addEventListener('click', function() {
        fecharNotificacao(notificacao);
    });
    
    // Auto-fechar após 5 segundos (apenas para sucesso e info)
    if (tipo === 'success' || tipo === 'info') {
        setTimeout(function() {
            fecharNotificacao(notificacao);
        }, 5000);
    }
    
    // Função para fechar a notificação com animação
    function fecharNotificacao(elemento) {
        elemento.classList.add('saindo');
        setTimeout(function() {
            if (elemento.parentNode) {
                elemento.parentNode.removeChild(elemento);
            }
        }, 300);
    }
    
    return notificacao;
}

// Function to attach CSRF token to all AJAX requests
function setupAjaxCSRFHandler() {
    // Define a função que será executada antes de cada requisição XMLHttpRequest
    var originalOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function() {
        var method = arguments[0].toUpperCase();
        var url = arguments[1];
        
        // Armazenar os argumentos originais
        var originalArguments = arguments;
        var xhr = this;
        
        // Só adicionar o token automático para métodos que modificam dados 
        // e que não sejam a própria requisição do token CSRF
        if ((method === 'POST' || method === 'PUT' || method === 'DELETE' || method === 'PATCH') &&
            url.indexOf('/api/get-csrf-token') === -1) {
            
            // Verificar se já temos o token antes de fazer o open
            if (csrfTokenCache && tokenExpiration && tokenExpiration > Date.now()) {
                // Se já temos um token válido, prosseguir com a requisição original
                originalOpen.apply(xhr, originalArguments);
                
                // Adicionar o cabeçalho CSRF automaticamente após o open
                xhr.setRequestHeader('X-CSRFToken', csrfTokenCache);
            } else {
                // Se não temos um token válido, buscar um primeiro
                getCSRFToken(function(token) {
                    // Agora que temos o token, fazer o open original
                    originalOpen.apply(xhr, originalArguments);
                    
                    // E adicionar o cabeçalho se temos um token
                    if (token) {
                        xhr.setRequestHeader('X-CSRFToken', token);
                    }
                });
                
                // Retornamos falso para que o open original não seja chamado imediatamente
                return false;
            }
        } else {
            // Para outros tipos de requisição, simplesmente chamar o open original
            originalOpen.apply(xhr, originalArguments);
        }
    };
    
    // Ajuste para jQuery se disponível
    if (window.jQuery) {
        jQuery.ajaxSetup({
            beforeSend: function(xhr, settings) {
                if (!/^(GET|HEAD|OPTIONS|TRACE)$/i.test(settings.type) && !this.crossDomain) {
                    getCSRFToken(function(token) {
                        xhr.setRequestHeader("X-CSRFToken", token);
                    });
                }
            }
        });
    }
} 