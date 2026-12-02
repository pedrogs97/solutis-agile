import { notifications } from '@mantine/notifications'
import type { AxiosError } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  buildAssetPayload,
  handleAssetMutationError,
} from '@/hooks/asset/useAssetDetail'

vi.mock('@mantine/notifications', () => ({
  notifications: {
    show: vi.fn(),
  },
}))

describe('buildAssetPayload', () => {
  it('sets code and registerNumber to null for HEADSET (typeId 10) when registerNumber is empty', () => {
    const payload = buildAssetPayload({
      typeId: '10',
      statusId: '1',
      description: '  headset plantronics  ',
      supplier: '  solutis  ',
      registerNumber: '',
      serialNumber: 'SN123',
      value: 250,
      msOffice: false,
      active: true,
    } as any)

    expect(payload.registerNumber).toBeNull()
    expect(payload.code).toBeNull()
    expect(payload.description).toBe('HEADSET PLANTRONICS')
    expect(payload.supplier).toBe('SOLUTIS')
  })

  it('sets code and registerNumber to null when registerNumber contains only whitespace', () => {
    const payload = buildAssetPayload({
      typeId: '10',
      statusId: '1',
      description: 'headset',
      supplier: 'fornecedor',
      registerNumber: '   ',
      value: 100,
    } as any)

    expect(payload.registerNumber).toBeNull()
    expect(payload.code).toBeNull()
  })

  it('pads registerNumber and code to 10 digits when a short registerNumber is provided', () => {
    const payload = buildAssetPayload({
      typeId: '1',
      statusId: '1',
      description: 'notebook dell',
      supplier: 'dell',
      registerNumber: '4593',
      serialNumber: 'ABC123',
      value: 5000,
    } as any)

    expect(payload.registerNumber).toBe('0000004593')
    expect(payload.code).toBe('0000004593')
  })

  it('preserves 12-digit registerNumber and code without truncating', () => {
    const payload = buildAssetPayload({
      typeId: '10',
      statusId: '1',
      description: 'headset',
      supplier: 'dell',
      registerNumber: '000000004593',
      value: 300,
    } as any)

    expect(payload.registerNumber).toBe('000000004593')
    expect(payload.code).toBe('000000004593')
  })

  it('sets code and registerNumber to null for non-patrimonial asset types', () => {
    const payload = buildAssetPayload({
      typeId: '4',
      statusId: '1',
      description: 'webcam logitech',
      supplier: 'logitech',
      registerNumber: '9999',
      value: 400,
    } as any)

    expect(payload.registerNumber).toBeNull()
    expect(payload.code).toBeNull()
  })
})

describe('handleAssetMutationError', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('displays API array error message in toast and skips setError for hidden code field', () => {
    const setError = vi.fn()
    const error = {
      response: {
        status: 400,
        data: [{ field: 'code', error: 'Este Código já existe.' }],
      },
    } as AxiosError

    handleAssetMutationError(error, setError, 'Não foi possível criar o ativo')

    expect(setError).not.toHaveBeenCalled()
    expect(notifications.show).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Erro',
        message: 'Este Código já existe.',
        color: 'red',
      }),
    )
  })

  it('maps snake_case register_number field error to registerNumber input and shows toast', () => {
    const setError = vi.fn()
    const error = {
      response: {
        status: 400,
        data: { field: 'register_number', error: 'Patrimônio já existe' },
      },
    } as AxiosError

    handleAssetMutationError(error, setError, 'Não foi possível criar o ativo')

    expect(setError).toHaveBeenCalledWith('registerNumber', {
      type: 'custom',
      message: 'Patrimônio já existe',
    })
    expect(notifications.show).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Erro',
        message: 'Patrimônio já existe',
        color: 'red',
      }),
    )
  })

  it('never exposes raw backend details on HTTP 500 errors', () => {
    const setError = vi.fn()
    const error = {
      response: {
        status: 500,
        data: { detail: 'IntegrityError: Duplicate entry on table asset' },
      },
    } as AxiosError

    handleAssetMutationError(error, setError, 'Não foi possível criar o ativo')

    expect(setError).not.toHaveBeenCalled()
    expect(notifications.show).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Erro',
        message: 'Não foi possível criar o ativo',
        color: 'red',
      }),
    )
  })
})
