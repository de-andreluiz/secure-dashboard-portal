// Prevenir mensagem de reenvio do formulário
if (window.history.replaceState) {
    window.history.replaceState(null, null, window.location.href);
}

// Formatação do CPF
const cpfInput = document.getElementById('cpf');
if (cpfInput) {
    cpfInput.addEventListener('input', function(e) {
        let value = e.target.value.replace(/\D/g, ''); // Remove caracteres não numéricos
        let formattedValue = '';
        
        // Permitir que o CPF tenha exatamente 11 dígitos
        if (value.length <= 11) {
            for (let i = 0; i < value.length; i++) {
                if (i === 3 || i === 6) formattedValue += '.';
                if (i === 9) formattedValue += '-';
                formattedValue += value[i];
            }
        }
        
        e.target.value = formattedValue;
        
        // Posiciona o cursor no final
        const cursorPos = formattedValue.length;
        e.target.setSelectionRange(cursorPos, cursorPos);
    });

    // Impede colar conteúdo não numérico
    cpfInput.addEventListener('paste', function(e) {
        e.preventDefault();
        const pastedText = (e.clipboardData || window.clipboardData).getData('text');
        const numbers = pastedText.replace(/\D/g, '').slice(0, 11);
        
        let formattedValue = '';
        for (let i = 0; i < numbers.length; i++) {
            if (i === 3 || i === 6) formattedValue += '.';
            if (i === 9) formattedValue += '-';
            formattedValue += numbers[i];
        }
        
        this.value = formattedValue;
    });
}

// Validação antes do envio do formulário
const loginForm = document.getElementById('loginForm');
if (loginForm) {
    loginForm.addEventListener('submit', function(e) {
        e.preventDefault(); // Previne o envio inicial

        const cpfInput = document.getElementById('cpf');
        const cpf = cpfInput.value;

        // Remove a formatação antes de enviar
        const cpfLimpo = cpf.replace(/[^\d]/g, '');

        // Verifica se o CPF é válido
        if (cpfLimpo.length !== 11) {
            alert('Por favor, digite o CPF no formato correto: 000.000.000-00');
            return;
        }

        // Cria um input hidden temporário com o CPF sem formatação
        const hiddenInput = document.createElement('input');
        hiddenInput.type = 'hidden';
        hiddenInput.name = 'cpf';
        hiddenInput.value = cpfLimpo;

        // Adiciona o input hidden ao formulário
        this.appendChild(hiddenInput);

        // Envia o formulário
        this.submit();
    });
}

// Toggle de visibilidade da senha
function togglePassword() {
    const passwordInput = document.getElementById('password');
    if (passwordInput) {
        const icon = event.target;
        
        if (passwordInput.type === 'password') {
            passwordInput.type = 'text';
            icon.textContent = 'visibility_off';
        } else {
            passwordInput.type = 'password';
            icon.textContent = 'visibility';
        }
    }
}

// Limpar formulário ao carregar a página
window.onload = function() {
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        loginForm.reset();
    }
}

// Limpar formulário ao voltar usando o botão do navegador
window.addEventListener('pageshow', function(event) {
    if (event.persisted) {
        const loginForm = document.getElementById('loginForm');
        const cpfInput = document.getElementById('cpf');
        const passwordInput = document.getElementById('password');
        
        if (loginForm) loginForm.reset();
        if (cpfInput) cpfInput.value = '';
        if (passwordInput) passwordInput.value = '';
    }
});

// Após o login bem-sucedido, substitua a entrada no histórico
window.history.replaceState(null, null, window.location.href);

document.addEventListener('DOMContentLoaded', function() {
    const closeButtons = document.querySelectorAll('.error-container .material-icons:last-child');
    closeButtons.forEach(button => {
        button.addEventListener('click', function() {
            this.parentElement.style.display = 'none';
        });
    });
});

// Sanitizar entradas antes de enviar
const sanitizeInput = function(input) {
  if (!input) return '';
  
  // Converte para string caso não seja
  input = String(input);
  
  // Limita o comprimento para prevenir DoS
  input = input.substring(0, 1000);
  
  // Remove caracteres potencialmente perigosos
  input = input.replace(/[<>'"&;()]/g, '');
  
  // Remove comandos SQL comuns (prevenção adicional)
  const sqlPatterns = [
    /SELECT/ig, /INSERT/ig, /UPDATE/ig, /DELETE/ig, /DROP/ig,
    /UNION/ig, /OR\s+1=1/ig, /AND\s+1=1/ig, /EXEC/ig, /XP_/ig
  ];
  
  sqlPatterns.forEach(pattern => {
    input = input.replace(pattern, '');
  });
  
  // Remove quebras de linha e tabs
  input = input.replace(/[\r\n\t]/g, '');
  
  return input.trim();
}

// Validação de CPF
function validarCPF(cpf) {
  // Remove caracteres não numéricos
  cpf = cpf.replace(/\D/g, '');
  
  // Verifica se tem 11 dígitos
  if (cpf.length !== 11) return false;
  
  // Verifica se todos os dígitos são iguais
  if (/^(\d)\1+$/.test(cpf)) return false;
  
  // Validação dos dígitos verificadores
  let soma = 0;
  let resto;
  
  for (let i = 1; i <= 9; i++) {
    soma += parseInt(cpf.substring(i-1, i)) * (11 - i);
  }
  
  resto = (soma * 10) % 11;
  if (resto === 10 || resto === 11) resto = 0;
  if (resto !== parseInt(cpf.substring(9, 10))) return false;
  
  soma = 0;
  for (let i = 1; i <= 10; i++) {
    soma += parseInt(cpf.substring(i-1, i)) * (12 - i);
  }
  
  resto = (soma * 10) % 11;
  if (resto === 10 || resto === 11) resto = 0;
  if (resto !== parseInt(cpf.substring(10, 11))) return false;
  
  return true;
}

// Função para aplicar a máscara e validar o CPF
function aplicarMascaraEValidarCPF(input) {
  if (!input) return;
  
  input.addEventListener('input', function(e) {
    // Remove tudo que não é dígito
    let cpf = e.target.value.replace(/\D/g, '');
    
    // Limita a 11 dígitos
    cpf = cpf.substring(0, 11);
    
    // Aplica a máscara
    if (cpf.length > 9) {
      cpf = cpf.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, "$1.$2.$3-$4");
    } else if (cpf.length > 6) {
      cpf = cpf.replace(/^(\d{3})(\d{3})(\d{3})/, "$1.$2.$3");
    } else if (cpf.length > 3) {
      cpf = cpf.replace(/^(\d{3})(\d{3})/, "$1.$2");
    }
    
    e.target.value = cpf;
    
    // Adiciona validação visual quando o CPF completo for digitado
    if (cpf.length === 14) {
      const cpfLimpo = cpf.replace(/\D/g, '');
      if (validarCPF(cpfLimpo)) {
        e.target.classList.remove('invalid-cpf');
        e.target.classList.add('valid-cpf');
      } else {
        e.target.classList.remove('valid-cpf');
        e.target.classList.add('invalid-cpf');
      }
    } else {
      e.target.classList.remove('valid-cpf', 'invalid-cpf');
    }
  });
}

// Função para adicionar mensagens de debug no contêiner de debug
function addDebugMessage(message, isError = false) {
    // Função removida - manter apenas o console.log para registro de erros
    if (isError) {
        console.error(message);
    } else {
        console.log(message);
    }
}

function atualizarStatusMsg(mensagem) {
    // Função removida - não usada mais
}

// Função simplificada para carregar o dashboard
function carregarDashboard() {
    // Verificar se estamos na página do dashboard com PowerBI
    const iframe = document.getElementById('powerbiFrame');
    if (!iframe) {
        console.log('powerbiFrame não encontrado na página');
        return;
    }
    
    // Obter código do dashboard da URL ou outro método
    const dashboardCodigo = iframe.getAttribute('data-dashboard-codigo');
    if (!dashboardCodigo) {
        console.log('Atributo data-dashboard-codigo não encontrado no iframe');
        return;
    }
    
    // Carregar diretamente via proxy
    const proxyUrl = '/powerbi-proxy/' + dashboardCodigo;
    iframe.src = proxyUrl;
}

// Verificar se jQuery está disponível antes de usar
document.addEventListener('DOMContentLoaded', function() {
    // Bloquear clique direito
    document.addEventListener('contextmenu', function(e) {
        e.preventDefault();
        alert('Ação bloqueada pela nossa política de privacidade.');
        return false;
    });
    
    // Bloquear teclas de desenvolvedor
    document.addEventListener('keydown', function(e) {
        if (e.key === 'F12' || 
            (e.ctrlKey && e.shiftKey && e.key === 'I') || 
            (e.ctrlKey && e.key === 'U')) {
            e.preventDefault();
            return false;
        }
    });
    
    // Verificar se estamos na página do dashboard
    const powerbiFrame = document.getElementById('powerbiFrame');
    if (powerbiFrame) {
        // Carregar o dashboard logo após o carregamento da página
        setTimeout(carregarDashboard, 500);
    }
}); 