// What a save request should do given the current state. Undo asks for a TARGET state ("be saved"/"be unsaved"),
// not a flip, so a double-click on Undo (or an Undo that arrives after the user already re-saved) is a no-op
// instead of undoing itself.
export type SaveAction = 'save' | 'unsave' | 'none'

export function saveAction(currentlySaved: boolean, desired: boolean): SaveAction {
  if (currentlySaved === desired) return 'none'
  return desired ? 'save' : 'unsave'
}
