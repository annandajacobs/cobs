import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

export type FieldErrors = Record<string, string>

/** Converte uma resposta de erro do DRF em mensagens por campo. */
export function parseApiError(error: unknown): { fields: FieldErrors; message: string } {
  const fields: FieldErrors = {}
  const general: string[] = []

  if (axios.isAxiosError(error) && error.response) {
    const { status, data } = error.response
    if (status === 429) {
      general.push('Muitas tentativas. Aguarde um minuto e tente novamente.')
    } else if (data && typeof data === 'object') {
      for (const [key, value] of Object.entries(data)) {
        const text = Array.isArray(value) ? value.join(' ') : String(value)
        if (key === 'non_field_errors' || key === 'detail') general.push(text)
        else fields[key] = text
      }
    }
  }

  if (!general.length && !Object.keys(fields).length) {
    general.push('Não foi possível concluir a operação. Tente novamente.')
  }
  return { fields, message: general.join(' ') }
}
