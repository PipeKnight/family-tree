-- Publish reviewed images locally, and keep relative research links working.
local repo = 'https://github.com/PipeKnight/family-tree/blob/main/'
local map_path = '../media/maps/bazarnaya-kensha-mikhailovskie-vyselki.png'
local map_name = 'bazarnaya-kensha-mikhailovskie-vyselki.png'
local charts = {
  ['population.png'] = true,
  ['1911-ethnography.png'] = true,
  ['1917-surnames.png'] = true,
  ['revision-households.png'] = true,
}
function Link(link)
  local target = link.target
  if target == map_path then
    link.target = 'assets/' .. map_name
    return link
  end
  if target:match('^https?://') or target:match('^#') then
    return link
  end
  if target:match('^/') or target:find(':', 1, true) or target:find('\\', 1, true) then
    return link.content
  end
  local path, tail = target:match('^([^?#]*)(.*)$')
  local parts = {'research'}
  for part in path:gmatch('[^/]+') do
    if part == '..' then
      if #parts == 0 then return link.content end
      table.remove(parts)
    elseif part ~= '.' then
      table.insert(parts, part)
    end
  end
  link.target = repo .. table.concat(parts, '/') .. tail
  return link
end
function Image(image)
  local name = image.src:match('^penza%-kensha%-data/([%w%-]+%.png)$')
  if image.src == map_path then
    name = map_name
    image.attributes.width = '844'
    image.attributes.height = '552'
  elseif not name or not charts[name] then
    error('Kensha article image must be a reviewed local asset: ' .. image.src)
  end
  image.src = 'assets/' .. name
  image.attributes.loading = 'lazy'
  return image
end
