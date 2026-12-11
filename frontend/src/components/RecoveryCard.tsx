import { useState, type FormEvent } from 'react'

const RECOVERY_REQUEST_TIMEOUT_MS = 60_000

interface RecoveryCardProps {
  recoveryApiUrl: string
  onSwitchToLogin: () => void
}

type RecoveryStep = 'request' | 'reset'

function getErrorMessage(data: unknown, fallback: string): string {
  if (typeof data === 'object' && data !== null && 'detail' in data) {
    const detail = data.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((item) => {
        if (typeof item === 'object' && item !== null && 'msg' in item && typeof item.msg === 'string') return item.msg
        return String(item)
      }).join(', ')
    }
  }
  return fallback
}

export function RecoveryCard({ recoveryApiUrl, onSwitchToLogin }: RecoveryCardProps) {
  const [step, setStep] = useState<RecoveryStep>('request')
  const [email, setEmail] = useState('')
  const [token, setToken] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  async function handleRequestToken(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage('')
    setSuccessMessage('')

    const trimmedEmail = email.trim()
    if (!trimmedEmail) {
      setErrorMessage('Por favor, informe seu e-mail.')
      return
    }

    setIsLoading(true)
    const controller = new AbortController()
    const timeoutId = window.setTimeout(
      () => controller.abort(),
      RECOVERY_REQUEST_TIMEOUT_MS,
    )

    try {
      const response = await fetch(`${recoveryApiUrl}/recovery/request`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: trimmedEmail }),
        signal: controller.signal,
      })

      const data: unknown = await response.json()

      if (!response.ok) {
        setErrorMessage(getErrorMessage(data, 'Não foi possível solicitar a recuperação. Verifique os dados.'))
        return
      }

      setSuccessMessage('Solicitação processada. Se o token foi enviado a você, cole-o abaixo para redefinir a senha.')
      if (typeof data === 'object' && data !== null && 'reset_token' in data && typeof data.reset_token === 'string') {
        setToken(data.reset_token)
      }
      setStep('reset')
    } catch (error) {
      setErrorMessage(
        error instanceof DOMException && error.name === 'AbortError'
          ? 'O serviço demorou para responder. Aguarde a ativação e tente novamente.'
          : 'Não foi possível conectar ao Recovery Service. Verifique se o serviço está ativo.',
      )
    } finally {
      window.clearTimeout(timeoutId)
      setIsLoading(false)
    }
  }

  async function handleResetPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage('')
    setSuccessMessage('')

    const trimmedToken = token.trim()
    if (!trimmedToken) {
      setErrorMessage('Por favor, informe o token de recuperação.')
      return
    }

    if (newPassword.length < 8) {
      setErrorMessage('A nova senha deve ter no mínimo 8 caracteres.')
      return
    }

    if (newPassword !== confirmPassword) {
      setErrorMessage('As senhas digitadas não conferem.')
      return
    }

    setIsLoading(true)
    const controller = new AbortController()
    const timeoutId = window.setTimeout(
      () => controller.abort(),
      RECOVERY_REQUEST_TIMEOUT_MS,
    )

    try {
      const response = await fetch(`${recoveryApiUrl}/recovery/reset`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          token: trimmedToken,
          new_password: newPassword,
        }),
        signal: controller.signal,
      })

      const data: unknown = await response.json()

      if (!response.ok) {
        setErrorMessage(getErrorMessage(data, 'Falha ao redefinir a senha. O token pode estar expirado ou incorreto.'))
        return
      }

      setSuccessMessage('Sua senha foi redefinida com sucesso! Redirecionando para o login...')
      setTimeout(() => {
        onSwitchToLogin()
      }, 1800)
    } catch (error) {
      setErrorMessage(
        error instanceof DOMException && error.name === 'AbortError'
          ? 'O serviço demorou para responder. Aguarde a ativação e tente novamente.'
          : 'Não foi possível conectar ao Recovery Service. Verifique se o serviço está ativo.',
      )
    } finally {
      window.clearTimeout(timeoutId)
      setIsLoading(false)
    }
  }

  return (
    <section className="login-card" aria-label="Recuperação de senha">
      <div className="login-card-icon" aria-hidden="true">🔑</div>
      <span className="login-card-eyebrow">RECUPERAÇÃO DE CONTA</span>
      <h2>Recuperar Senha</h2>
      <p className="login-card-description">
        {step === 'request'
          ? 'Informe o e-mail cadastrado para gerar seu código de redefinição.'
          : 'Insira o token recebido e escolha sua nova senha de acesso.'}
      </p>

      {errorMessage && (
        <div className="auth-alert auth-alert-error" role="alert">
          <span>⚠️</span> {errorMessage}
        </div>
      )}

      {successMessage && (
        <div className="auth-alert auth-alert-success" role="status">
          <span>✅</span> {successMessage}
        </div>
      )}

      {step === 'request' ? (
        <form className="login-form" onSubmit={handleRequestToken}>
          <label htmlFor="rec-email">E-mail da sua conta</label>
          <input
            id="rec-email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="seuemail@exemplo.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          <button className="login-submit" type="submit" disabled={isLoading}>
            <span>{isLoading ? 'Solicitando...' : 'Enviar Código de Recuperação'}</span>
            {!isLoading && <span aria-hidden="true">→</span>}
          </button>
        </form>
      ) : (
        <form className="login-form" onSubmit={handleResetPassword}>
          <label htmlFor="rec-token">Token de Recuperação</label>
          <input
            id="rec-token"
            name="token"
            type="text"
            placeholder="Cole o token de recuperação"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            required
          />

          <div className="password-label-row">
            <label htmlFor="rec-new-password">Nova Senha (mín. 8 caracteres)</label>
          </div>
          <div className="password-input-wrap">
            <input
              id="rec-new-password"
              name="newPassword"
              type={showPassword ? 'text' : 'password'}
              autoComplete="new-password"
              placeholder="Digite a nova senha"
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
            <button
              className="password-toggle"
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
            >
              {showPassword ? 'ocultar' : 'mostrar'}
            </button>
          </div>

          <label htmlFor="rec-confirm-password">Confirmar Nova Senha</label>
          <input
            id="rec-confirm-password"
            name="confirmPassword"
            type={showPassword ? 'text' : 'password'}
            autoComplete="new-password"
            placeholder="Repita a nova senha"
            minLength={8}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />

          <button className="login-submit" type="submit" disabled={isLoading}>
            <span>{isLoading ? 'Redefinindo...' : 'Atualizar Minha Senha'}</span>
            {!isLoading && <span aria-hidden="true">✓</span>}
          </button>
        </form>
      )}

      <div className="auth-footer-links">
        {step === 'reset' && (
          <button
            className="link-button"
            type="button"
            onClick={() => {
              setStep('request')
              setErrorMessage('')
              setSuccessMessage('')
            }}
          >
            ← Pedir outro código
          </button>
        )}
        <button
          className="link-button"
          type="button"
          onClick={onSwitchToLogin}
        >
          Lembrou a senha? Voltar ao login
        </button>
      </div>
    </section>
  )
}

