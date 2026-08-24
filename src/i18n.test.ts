import { describe, expect, it } from 'vitest'
import { localizeBackendError, localizeBackendText, translate } from './i18n'

describe('interface localization', () => {
  it('returns the selected interface language', () => {
    expect(translate('zh', 'downloadResult')).toBe('下载结果')
    expect(translate('en', 'downloadResult')).toBe('Download result')
  })

  it('localizes backend phases and error codes for English mode', () => {
    expect(localizeBackendText('en', '正在应用马赛克')).toBe('Applying edits')
    expect(localizeBackendError('en', 'file_too_large', '单个文件不能超过 250 MB。')).toBe('Files larger than 250 MB are not supported.')
  })

  it('localizes dynamic compression warnings', () => {
    expect(localizeBackendText('en', '已按设置将输出尺寸调整为 800 × 600（50%）。')).toBe('Output dimensions were set to 800 × 600 (50%).')
  })
})
