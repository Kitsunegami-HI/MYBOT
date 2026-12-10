mergeInto(LibraryManager.library, {
  MyBotSceneState: function(state, message) {
    window.mybotSceneState(UTF8ToString(state), UTF8ToString(message));
  }
});
