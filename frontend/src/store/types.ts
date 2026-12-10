// What the screens may know about the server: its shapes and its one error. Screens import these
// from here, never from api/, so the store stays the only door to the server.
export type * from '../api/types'
export { ApiError, shown } from '../api/errors'
