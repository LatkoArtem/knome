import { Component } from 'react'
import i18n from '../i18n'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, info) {
    console.error('ErrorBoundary caught:', error, info)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center min-h-screen px-6 text-center">
          <h2 className="text-lg font-semibold text-zinc-100 mb-2">
            {i18n.t('error.title')}
          </h2>
          <p className="text-sm text-zinc-400 mb-6 max-w-xs">
            {this.state.error?.message || i18n.t('error.unknown')}
          </p>
          <button
            onClick={() => { this.setState({ hasError: false, error: null }); window.location.href = import.meta.env.BASE_URL }}
            className="btn-primary"
          >
            {i18n.t('error.back')}
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
